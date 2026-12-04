from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from bookings import notify
from bookings.forms import ReportForm
from bookings.models import Booking, Report
from tutormatch.files import serve_private

from . import services
from .forms import MessageForm
from .models import Conversation, Message

POLL_LIMIT = 200   # messages shown when a thread opens; older ones load with "Show earlier"


def is_ajax(request):
    return request.headers.get("x-requested-with") == "fetch"


def party_conversation(request, pk):
    conv = get_object_or_404(Conversation.objects.select_related("student", "tutor"), pk=pk)
    if not conv.is_party(request.user):
        raise Http404
    return conv


def render_messages(request, conv, items, prev=None):
    """Bubbles with day separators. `prev` is the message just before `items`, for the first separator."""
    now = timezone.now()
    for m in items:
        m.deletable = services.can_delete(m, request.user, now)
    return render_to_string("chat/_messages.html", {
        "items": items, "prev_day": timezone.localtime(prev.created_at).date() if prev else None,
        "me": request.user, "conv": conv,
    }, request=request)


@login_required
def inbox(request, pk=None):
    chats = list(services.chats_for(request.user))
    lasts = Message.objects.in_bulk([c.last_id for c in chats if c.last_id])
    for c in chats:
        c.other_user, c.last = c.other(request.user), lasts.get(c.last_id)
    conv = party_conversation(request, pk) if pk else None
    ctx = {"chats": chats, "conv": conv, "today": timezone.localdate().isoformat()}
    if conv:
        services.mark_read(conv, request.user)
        for c in chats:
            if c.pk == conv.pk:
                c.unread = 0
        qs = conv.messages.select_related("sender").order_by("-created_at", "-pk")
        before = request.GET.get("before", "")
        if before.isdigit():
            qs = qs.filter(pk__lt=int(before))
        page = list(qs[:POLL_LIMIT + 1])
        has_more = len(page) > POLL_LIMIT
        items = list(reversed(page[:POLL_LIMIT]))
        ok, why = services.writable(conv, request.user)
        other = conv.other(request.user)
        ctx.update({
            "other": other, "items": items, "has_more": has_more, "messages_html": render_messages(request, conv, items),
            "writable": ok, "closed_reason": why, "closes_at": services.closes_at(conv) if ok else None,
            "form": MessageForm(), "seen_id": services.seen_id(conv, request.user),
            "i_blocked": services.Block.objects.filter(blocker=request.user, blocked=other).exists(),
            "last_id": items[-1].pk if items else 0,
            "booking": Booking.objects.filter(student_id=conv.student_id, tutor_id=conv.tutor_id,
                                              status__in=services.OPENING).order_by("-date", "-start_time").first(),
        })
    return render(request, "chat/inbox.html", ctx)


@login_required
def start(request, booking_pk):
    """The Message button on a confirmed booking."""
    b = get_object_or_404(Booking, pk=booking_pk)
    if not b.is_party(request.user):
        raise Http404
    conv = services.open_for_booking(b)
    if not conv:
        messages.error(request, "Chat opens once the tutor confirms the session.")
        return redirect("booking_detail", pk=b.pk)
    return redirect(conv)


@login_required
@require_GET
def poll(request, pk):
    conv = party_conversation(request, pk)
    after = request.GET.get("after", "0")
    after = int(after) if after.isdigit() else 0
    if request.GET.get("visible") == "1":
        services.mark_read(conv, request.user)
    new, deleted = services.updates(conv, request.user, after)
    prev = conv.messages.filter(pk__lte=after).order_by("-pk").first() if new else None
    conv.refresh_from_db(fields=["student_read_at", "tutor_read_at"])
    ok, why = services.writable(conv, request.user)
    services.maybe_send_unread_emails()
    return JsonResponse({
        "html": render_messages(request, conv, new, prev) if new else "",
        "last_id": new[-1].pk if new else after, "deleted": deleted,
        "seen_id": services.seen_id(conv, request.user), "writable": ok, "reason": why,
        "unread": services.unread_total(request.user),
    })


@login_required
@require_POST
def send(request, pk):
    conv = party_conversation(request, pk)
    form = MessageForm(request.POST, request.FILES)
    error = None
    if form.is_valid():
        try:
            msg = services.send(conv, request.user, form.cleaned_data["body"], form.cleaned_data["image"])
        except services.ChatError as e:
            error = str(e)
    else:
        error = " ".join(e for errs in form.errors.values() for e in errs)
    if is_ajax(request):
        if error:
            return JsonResponse({"error": error}, status=400)
        return JsonResponse({"ok": True, "id": msg.pk})
    if error:
        messages.error(request, error)
    return redirect(conv)


@login_required
@require_POST
def delete(request, msg_pk):
    msg = get_object_or_404(Message.objects.select_related("conversation"), pk=msg_pk)
    if not msg.conversation.is_party(request.user):
        raise Http404
    try:
        services.delete(msg, request.user)
        error = None
    except services.ChatError as e:
        error = str(e)
    if is_ajax(request):
        return JsonResponse({"error": error}, status=400) if error else JsonResponse({"ok": True})
    if error:
        messages.error(request, error)
    return redirect(msg.conversation)


@login_required
@require_POST
def block(request, pk):
    conv = party_conversation(request, pk)
    other = conv.other(request.user)
    if request.POST.get("action") == "unblock":
        services.unblock(request.user, other)
        messages.success(request, f"You unblocked {other.full_name}.")
    else:
        services.block(request.user, other)
        messages.success(request, f"You blocked {other.full_name}. They can’t message you or book new sessions with you.")
    return redirect(conv)


@login_required
def report(request, pk):
    conv = party_conversation(request, pk)
    other = conv.other(request.user)
    form = ReportForm(request.POST or None, request.FILES or None, reporter=request.user)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            r = form.save(commit=False)
            r.reporter, r.reported_user, r.conversation = request.user, other, conv
            r.save()
            notify.report_status(r)
        messages.success(request, "Thanks. Your report was sent to the TutorMatch team.")
        return redirect("report_detail", pk=r.pk)
    return render(request, "chat/report_form.html", {"conv": conv, "other": other, "form": form})


def staff_may_read(user, conv):
    """Staff see a chat only through a report about that pair, and only with the view_chats permission."""
    if not (user.is_staff and user.has_perm("staff.view_chats")):
        return False
    return Report.objects.filter(conversation=conv).exists() or Report.objects.filter(
        booking__student_id=conv.student_id, booking__tutor_id=conv.tutor_id).exists()


@login_required
def image(request, msg_pk):
    msg = get_object_or_404(Message.objects.select_related("conversation"), pk=msg_pk)
    conv = msg.conversation
    if msg.is_deleted or not (conv.is_party(request.user) or staff_may_read(request.user, conv)):
        raise Http404
    return serve_private(msg.image)


@login_required
@require_GET
def unread(request):
    services.maybe_send_unread_emails()
    return JsonResponse({"count": services.unread_total(request.user)})
