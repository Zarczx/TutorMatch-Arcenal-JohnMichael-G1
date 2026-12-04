"""Staff dashboard at /staff/. Every view needs is_staff (others get a plain 404) plus a permission per action."""
from datetime import datetime, time, timedelta
from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.db.models.functions import TruncWeek
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.models import User
from bookings.models import Booking, Report
from bookings.policy import strike_counts
from core.models import SiteSettings
from directory.models import AvailabilitySlot, Subject
from directory.views import with_stats

from . import services
from .forms import MergeForm, NoteForm, ReportActionForm, SiteSettingsForm, SubjectForm, UserActionForm
from .models import StaffAction

TS = User.TutorStatus


def staff_view(perm=None):
    """Only staff may open staff pages (others get a 404, so the URLs aren't revealed). POSTs also need `perm`."""
    def decorator(view):
        @login_required
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if not request.user.is_staff:
                raise Http404
            if perm and request.method == "POST" and not request.user.has_perm(f"staff.{perm}"):
                raise PermissionDenied
            return view(request, *args, **kwargs)
        return wrapper
    return decorator


def week_start(now=None):
    today = timezone.localdate(now)
    return today - timedelta(days=today.weekday())


@staff_view()
def overview(request):
    now = timezone.localtime()
    monday = week_start()
    month_start = now.date().replace(day=1)
    monday_dt = timezone.make_aware(datetime.combine(monday, time.min))
    tiles = [
        {"label": "Tutors waiting for approval", "tone": "accent", "url": "staff:tutors", "q": "",
         "n": User.objects.filter(role="tutor", tutor_status=TS.PENDING).count()},
        {"label": "Open reports", "url": "staff:reports", "q": "",
         "n": Report.objects.exclude(status=Report.Status.RESOLVED).count()},
        {"label": "Flagged users", "url": "staff:users", "q": "?flagged=1",
         "n": User.objects.filter(flagged_at__isnull=False).count()},
        {"label": "Sessions this week", "url": "staff:bookings", "q": "?when=week",
         "n": Booking.objects.filter(date__gte=monday, date__lt=monday + timedelta(days=7)).count()},
        {"label": "Completed this month", "url": "staff:bookings", "q": "?when=month&status=completed",
         "n": Booking.objects.filter(status="completed", date__gte=month_start).count()},
        {"label": "New users this week", "url": "staff:users", "q": "?new=1",
         "n": User.objects.filter(date_joined__gte=monday_dt).count()},
    ]

    # Bookings requested per week, last 8 weeks
    first = monday - timedelta(weeks=7)
    first_dt = timezone.make_aware(datetime.combine(first, time.min))
    rows = (Booking.objects.filter(created_at__gte=first_dt).annotate(w=TruncWeek("created_at"))
            .values("w").annotate(n=Count("id")))
    per_week = {timezone.localtime(r["w"]).date() if timezone.is_aware(r["w"]) else r["w"].date(): r["n"] for r in rows}
    weeks = [(first + timedelta(weeks=i)) for i in range(8)]
    counts = [per_week.get(w, 0) for w in weeks]
    top = max(counts + [1])
    chart = [{"label": f"{w:%b} {w.day}", "n": n, "pct": round(n * 100 / top)} for w, n in zip(weeks, counts)]
    return render(request, "staff/overview.html", {
        "tiles": tiles, "chart": chart, "recent": StaffAction.objects.select_related("actor", "target_user")[:8],
    })


# ---------- Tutor approval ----------
@staff_view()
def tutors(request):
    status = request.GET.get("status", TS.PENDING)
    qs = User.objects.filter(role="tutor").prefetch_related("teaches", "proofs").order_by("tutor_submitted_at", "date_joined")
    if status in TS.values:
        qs = qs.filter(tutor_status=status)
    counts = dict(User.objects.filter(role="tutor").values_list("tutor_status").annotate(n=Count("id")))
    return render(request, "staff/tutors.html", {
        "tutors": qs, "status": status, "statuses": [(v, l, counts.get(v, 0)) for v, l in TS.choices],
    })


@staff_view("review_tutors")
def tutor_review(request, pk):
    tutor = get_object_or_404(with_stats(User.objects.filter(role="tutor")).prefetch_related("teaches", "slots"), pk=pk)
    form = NoteForm(request.POST or None, label="Reason (required)", placeholder="Shown to the tutor")
    if request.method == "POST":
        action = request.POST.get("action")
        allowed = {"approve": TS.APPROVED, "changes": TS.CHANGES, "reject": TS.REJECTED, "revoke": TS.REVOKED}
        if action not in allowed:
            raise PermissionDenied
        if action == "revoke" and tutor.tutor_status != TS.APPROVED:
            messages.error(request, "Only approved tutors can have their approval revoked.")
        elif action == "approve":
            services.set_tutor_status(request.user, tutor, TS.APPROVED, request.POST.get("note", "").strip())
            messages.success(request, f"{tutor.full_name} is approved and notified.")
            return redirect("staff:tutors")
        elif form.is_valid():
            services.set_tutor_status(request.user, tutor, allowed[action], form.cleaned_data["note"])
            messages.success(request, f"Done. {tutor.full_name} was notified.")
            return redirect("staff:tutors")
        else:
            messages.error(request, "A reason is required for this action.")
    return render(request, "staff/tutor_review.html", {
        "t": tutor, "form": form, "days": AvailabilitySlot.Day.choices, "proofs": tutor.proofs.all(),
        "history": StaffAction.objects.filter(target_user=tutor).select_related("actor")[:20],
        "site": SiteSettings.load(),
    })


# ---------- Subjects ----------
@staff_view("manage_subjects")
def subjects(request):
    add_form = SubjectForm(request.POST if request.POST.get("form") == "add" else None, prefix="add")
    merge_form = MergeForm(request.POST if request.POST.get("form") == "merge" else None, prefix="merge")
    if request.method == "POST":
        kind = request.POST.get("form")
        if kind == "add" and add_form.is_valid():
            s = add_form.save()
            services.log(request.user, StaffAction.Kind.SUBJECT_ADDED, s.label, subject=s)
            messages.success(request, f"Added {s.name}.")
            return redirect("staff:subjects")
        if kind == "merge" and merge_form.is_valid():
            note = services.merge_subjects(request.user, merge_form.cleaned_data["source"], merge_form.cleaned_data["target"])
            messages.success(request, note)
            return redirect("staff:subjects")
        if kind in ("edit", "archive", "restore"):
            s = get_object_or_404(Subject, pk=request.POST.get("pk"))
            if kind == "edit":
                f = SubjectForm(request.POST, instance=s, prefix=f"s{s.pk}")
                if f.is_valid():
                    old = s.label
                    f.save()
                    services.log(request.user, StaffAction.Kind.SUBJECT_EDITED, f"{old} → {s.label}", subject=s)
                    messages.success(request, "Subject saved.")
                else:
                    messages.error(request, " ".join(e for errs in f.errors.values() for e in errs))
            else:
                s.is_archived = kind == "archive"
                s.save(update_fields=["is_archived"])
                services.log(request.user, StaffAction.Kind.SUBJECT_ARCHIVED if s.is_archived else StaffAction.Kind.SUBJECT_RESTORED,
                             s.label, subject=s)
                messages.success(request, f"{s.name} {'archived' if s.is_archived else 'restored'}.")
            return redirect("staff:subjects")
        messages.error(request, "Please fix the highlighted fields.")
    rows = services.subjects_with_counts().order_by("is_archived", "name")
    return render(request, "staff/subjects.html", {
        "rows": [(s, SubjectForm(instance=s, prefix=f"s{s.pk}")) for s in rows],
        "add_form": add_form, "merge_form": merge_form,
    })


# ---------- Settings ----------
@staff_view("change_site_settings")
def site_settings(request):
    site, _ = SiteSettings.objects.get_or_create(pk=1)
    form = SiteSettingsForm(request.POST or None, instance=site)
    if request.method == "POST":
        if form.is_valid():
            changed = [f"{form.fields[n].label}: {form.initial.get(n)} → {form.cleaned_data[n]}" for n in form.changed_data]
            if changed:
                flagged = services.save_settings(request.user, form.save(commit=False), changed)
                messages.success(request, "Settings saved." + (f" {flagged} tutor{'s' if flagged != 1 else ''} outside the new "
                                                               "rate range were flagged and asked to update." if flagged else ""))
            else:
                messages.success(request, "Nothing changed.")
            return redirect("staff:settings")
        messages.error(request, "Please fix the highlighted fields.")
    out_of_range = User.objects.filter(role="tutor").filter(
        Q(hourly_rate__gt=site.max_hourly_rate) | Q(hourly_rate__lt=site.min_hourly_rate))
    return render(request, "staff/settings.html", {
        "form": form, "site": site, "out_of_range": out_of_range,
        "history": StaffAction.objects.filter(kind=StaffAction.Kind.SETTINGS_CHANGED).select_related("actor")[:10],
    })


# ---------- Reports ----------
@staff_view()
def reports(request):
    qs = Report.objects.select_related("reporter", "reported_user", "booking__subject")
    status, reason = request.GET.get("status", "open"), request.GET.get("reason", "")
    date_from, date_to = request.GET.get("from", ""), request.GET.get("to", "")
    if status == "open":
        qs = qs.exclude(status=Report.Status.RESOLVED)
    elif status in Report.Status.values:
        qs = qs.filter(status=status)
    if reason in Report.Reason.values:
        qs = qs.filter(reason=reason)
    try:
        if date_from:
            qs = qs.filter(created_at__date__gte=datetime.strptime(date_from, "%Y-%m-%d").date())
        if date_to:
            qs = qs.filter(created_at__date__lte=datetime.strptime(date_to, "%Y-%m-%d").date())
    except ValueError:
        messages.error(request, "Dates must look like 2026-12-04.")
    pager = Paginator(qs, 25).get_page(request.GET.get("page"))
    return render(request, "staff/reports.html", {
        "pager": pager, "status": status, "reason": reason, "date_from": date_from, "date_to": date_to,
        "statuses": [("open", "Open")] + list(Report.Status.choices) + [("all", "All")], "reasons": Report.Reason.choices,
    })


@staff_view("manage_reports")
def report_review(request, pk):
    report = get_object_or_404(Report.objects.select_related("reporter", "reported_user", "booking__subject",
                                                              "booking__tutor", "booking__student"), pk=pk)
    form = ReportActionForm(request.POST or None)
    if request.method == "POST":
        if request.POST.get("start_review"):
            services.start_review(request.user, report)
            messages.success(request, "Marked as under review. The reporter was notified.")
            return redirect("staff:report", pk=pk)
        if report.status == Report.Status.RESOLVED:
            messages.error(request, "This report is already resolved.")
        elif form.is_valid():
            d = form.cleaned_data
            services.resolve_report(request.user, report, d["action"], d["note"], d.get("days"), d.get("confirm_no_show"))
            messages.success(request, "Report resolved. Both the reporter and the user were notified where needed.")
            return redirect("staff:reports")
        else:
            messages.error(request, "Please fix the highlighted fields.")
    return render(request, "staff/report_review.html", {
        "r": report, "form": form,
        "reporter_strikes": strike_counts(report.reporter), "reported_strikes": strike_counts(report.reported_user),
        "history": StaffAction.objects.filter(report=report).select_related("actor"),
        "other_reports": Report.objects.filter(reported_user=report.reported_user).exclude(pk=report.pk)[:5],
        "chat": chat_context(request, report),
    })


def report_conversation(report):
    """The chat a report is about: the one it was sent from, or the session pair's conversation."""
    from chat.models import Conversation
    if report.conversation_id:
        return report.conversation
    if report.booking_id:
        return Conversation.objects.filter(student_id=report.booking.student_id, tutor_id=report.booking.tutor_id).first()
    return None


def chat_context(request, report):
    """A link to the related conversation. Reading it is a separate, logged step (see report_chat)."""
    conv = report_conversation(report)
    if not conv:
        return None
    return {"conv": conv, "count": conv.messages.count(), "allowed": request.user.has_perm("staff.view_chats"),
            "from_chat": bool(report.conversation_id)}


@staff_view()
def report_chat(request, pk):
    """Read-only view of the reported pair's chat. Every opening is written to the audit log."""
    if not request.user.has_perm("staff.view_chats"):
        raise PermissionDenied
    report = get_object_or_404(Report.objects.select_related("reporter", "reported_user", "booking"), pk=pk)
    conv = report_conversation(report)
    if not conv:
        raise Http404
    services.log(request.user, StaffAction.Kind.CHAT_VIEWED, f"Opened the chat between {conv.student.full_name} "
                 f"and {conv.tutor.full_name} from report {report.pk}.", report=report, target_user=report.reported_user)
    items = list(conv.messages.select_related("sender"))
    return render(request, "staff/report_chat.html", {"r": report, "conv": conv, "items": items})


# ---------- Users ----------
@staff_view()
def users(request):
    q = request.GET.get("q", "").strip()
    role = request.GET.get("role", "")
    qs = User.objects.annotate(
        n_bookings=Count("bookings_made", distinct=True) + Count("bookings_received", distinct=True),
        n_reports=Count("reports_against", distinct=True)).order_by("-date_joined")
    if q:
        qs = qs.filter(Q(username__icontains=q) | Q(email__icontains=q) | Q(first_name__icontains=q)
                       | Q(last_name__icontains=q))
    if role in ("student", "tutor"):
        qs = qs.filter(role=role)
    if role == "staff":
        qs = qs.filter(is_staff=True)
    if request.GET.get("flagged"):
        qs = qs.filter(flagged_at__isnull=False)
    if request.GET.get("restricted"):
        qs = qs.filter(Q(is_banned=True) | Q(suspended_until__gt=timezone.now()))
    if request.GET.get("new"):
        qs = qs.filter(date_joined__gte=timezone.make_aware(datetime.combine(week_start(), time.min)))
    if request.GET.get("unverified"):
        qs = qs.filter(email_verified=False)
    pager = Paginator(qs, 30).get_page(request.GET.get("page"))
    return render(request, "staff/users.html", {"pager": pager, "q": q, "role": role, "params": request.GET})


@staff_view("manage_users")
def user_detail(request, pk):
    u = get_object_or_404(User, pk=pk)
    form = UserActionForm(request.POST or None)
    if request.method == "POST":
        if u == request.user or u.is_superuser and not request.user.is_superuser:
            raise PermissionDenied
        if form.is_valid():
            d = form.cleaned_data
            {"warn": lambda: services.warn_user(request.user, u, d["note"]),
             "suspend": lambda: services.suspend_user(request.user, u, d["days"], d["note"]),
             "ban": lambda: services.ban_user(request.user, u, d["note"]),
             "reinstate": lambda: services.reinstate_user(request.user, u, d["note"]),
             "clear_flag": lambda: services.clear_flag(request.user, u, d["note"])}[d["action"]]()
            messages.success(request, "Done. The action is in the audit log.")
            return redirect("staff:user", pk=pk)
        messages.error(request, "Please fix the highlighted fields.")
    bookings = Booking.objects.filter(Q(student=u) | Q(tutor=u)).select_related("student", "tutor", "subject").order_by("-date")
    return render(request, "staff/user_detail.html", {
        "u": u, "form": form, "strikes": strike_counts(u), "bookings": bookings[:10], "booking_total": bookings.count(),
        "reports_against": Report.objects.filter(reported_user=u).select_related("reporter")[:10],
        "reports_made": Report.objects.filter(reporter=u).select_related("reported_user")[:10],
        "history": StaffAction.objects.filter(target_user=u).select_related("actor")[:30],
        "late": Booking.objects.filter(cancelled_by=u, is_late_cancellation=True).order_by("-cancelled_at")[:10],
    })


@staff_view()
def bookings(request):
    qs = Booking.objects.select_related("student", "tutor", "subject").order_by("-date", "-start_time")
    when, status = request.GET.get("when", ""), request.GET.get("status", "")
    monday = week_start()
    if when == "week":
        qs = qs.filter(date__gte=monday, date__lt=monday + timedelta(days=7))
    elif when == "month":
        qs = qs.filter(date__gte=timezone.localdate().replace(day=1))
    if status in Booking.Status.values:
        qs = qs.filter(status=status)
    pager = Paginator(qs, 30).get_page(request.GET.get("page"))
    return render(request, "staff/bookings.html", {"pager": pager, "when": when, "status": status,
                                                   "statuses": Booking.Status.choices})


@staff_view()
def audit(request):
    qs = StaffAction.objects.select_related("actor", "target_user", "report", "subject")
    kind = request.GET.get("kind", "")
    if kind in StaffAction.Kind.values:
        qs = qs.filter(kind=kind)
    pager = Paginator(qs, 40).get_page(request.GET.get("page"))
    return render(request, "staff/audit.html", {"pager": pager, "kind": kind, "kinds": StaffAction.Kind.choices})
