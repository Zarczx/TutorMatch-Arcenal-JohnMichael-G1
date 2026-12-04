from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.db.models import F
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from bookings.reports import sessions_per_subject, student_progress, summary, tutor_performance
from directory.models import AvailabilitySlot
from directory.views import with_stats

from tutormatch.files import serve_private

from . import verification
from .decorators import role_required
from .forms import ChangeEmailForm, LoginForm, ProfileForm, ProofForm, RegisterForm
from .models import TutorProof, User, bookable_tutors


def register(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    role = request.GET.get("role")
    initial = {"role": role if role in User.Role.values else User.Role.STUDENT}
    form = RegisterForm(request.POST or None, initial=initial)
    if request.method == "POST":
        if form.is_valid():
            user = form.save()  # password is hashed by Django's auth system
            login(request, user, backend="accounts.backends.EmailOrUsernameBackend")
            if user.needs_verification:
                verification.send_verification(request, user)
                return redirect("verify_email")
            messages.success(request, "Account created. Welcome to TutorMatch!")
            return redirect("dashboard")
        messages.error(request, "Please fix the highlighted fields.")
    return render(request, "accounts/register.html", {"form": form})


class LoginView(auth_views.LoginView):
    template_name = "accounts/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True

    def dispatch(self, request, *args, **kwargs):
        if request.method == "GET" and request.GET.get("next") and not request.user.is_authenticated:
            messages.error(request, "Please log in to view that page.")
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        messages.success(self.request, f"Welcome back, {form.get_user().first_name or form.get_user().username}!")
        return super().form_valid(form)

    def form_invalid(self, form):
        # The page shows the error above the form (see login.html), next to the fields it is about.
        return super().form_invalid(form)


@require_POST
def logout_view(request):
    logout(request)
    messages.success(request, "You have been logged out.")
    return redirect("login")


@login_required
def dashboard(request):
    """Send each user to the dashboard for their role."""
    return redirect("tutor_dashboard" if request.user.role == User.Role.TUTOR else "student_dashboard")


@role_required(User.Role.STUDENT)
def student_dashboard(request):
    ctx = summary(request.user)
    ctx.update(student_progress(request.user))
    ctx["days"] = AvailabilitySlot.Day.choices
    ctx["top_tutors"] = (with_stats(bookable_tutors().filter(teaches__isnull=False).distinct())
                         .prefetch_related("teaches", "slots")
                         .order_by(F("avg_rating").desc(nulls_last=True), "-review_count", "-sessions_done", "first_name")[:8])
    return render(request, "accounts/dashboard_student.html", ctx)


@role_required(User.Role.TUTOR)
def tutor_dashboard(request):
    ctx = summary(request.user)
    ctx.update(tutor_performance(request.user))
    ctx["pending"] = request.user.bookings_received.filter(status="pending").select_related("student", "subject")[:5]
    ctx["subject_report"] = sessions_per_subject()[:6]
    ctx["slot_count"] = request.user.slots.count()
    return render(request, "accounts/dashboard_tutor.html", ctx)


@login_required
def profile(request):
    return render(request, "accounts/profile.html")  # always the logged-in user's own profile


@login_required
def profile_edit(request):
    user = User.objects.get(pk=request.user.pk)  # only ever edits the current user
    form = ProfileForm(request.POST or None, request.FILES or None, instance=user)
    if request.method == "POST":
        if form.is_valid():
            user = form.save()
            if form.email_change:
                verification.send_verification(request, user)
                messages.success(request, f"Profile updated. We sent a link to {form.email_change}. "
                                          "Your email changes once you open it.")
            else:
                messages.success(request, "Profile updated.")
            return redirect("profile")
        messages.error(request, "Please fix the highlighted fields.")
    return render(request, "accounts/profile_edit.html", {"form": form})


@login_required
def verify_email(request):
    """The only page an unconfirmed account sees: resend the link or fix the address."""
    user = request.user
    if not user.needs_verification and not user.pending_email:
        return redirect("dashboard")
    return render(request, "accounts/verify_email.html", {
        "target": verification.target_email(user), "wait": verification.resend_wait(user),
        "change_form": ChangeEmailForm(user=user), "is_change": user.email_verified and bool(user.pending_email),
    })


@login_required
@require_POST
def verify_resend(request):
    user = request.user
    wait = verification.resend_wait(user)
    if not (user.needs_verification or user.pending_email):
        return redirect("dashboard")
    if wait:
        minutes = (wait + 59) // 60
        messages.error(request, f"Please wait {wait} seconds before asking again." if wait < 120
                       else f"You’ve asked for several links. Try again in about {minutes} minutes.")
    elif verification.send_verification(request, user):
        messages.success(request, f"We sent a new link to {verification.target_email(user)}.")
    else:
        messages.error(request, "We couldn’t send the email just now. Try again in a minute.")
    return redirect("verify_email")


@login_required
@require_POST
def verify_change(request):
    """Fix the address on an unconfirmed account, or cancel a pending change on a confirmed one."""
    user = request.user
    if user.email_verified and request.POST.get("cancel"):
        user.pending_email, user.verify_nonce = "", ""
        user.save(update_fields=["pending_email", "verify_nonce"])
        messages.success(request, "Email change cancelled.")
        return redirect("profile")
    form = ChangeEmailForm(request.POST, user=user)
    if not form.is_valid():
        return render(request, "accounts/verify_email.html", {
            "target": verification.target_email(user), "wait": verification.resend_wait(user),
            "change_form": form, "show_change": True, "is_change": user.email_verified and bool(user.pending_email),
        })
    if verification.resend_wait(user):
        messages.error(request, "Please wait a minute before sending another link.")
        return redirect("verify_email")
    if user.email_verified:
        user.pending_email = form.cleaned_data["email"]
    else:
        user.email = form.cleaned_data["email"]
    user.save(update_fields=["email", "pending_email"])
    verification.send_verification(request, user)
    messages.success(request, f"Address updated. We sent a link to {verification.target_email(user)}.")
    return redirect("verify_email")


def verify_confirm(request, token):
    """Opened from the email. Works whether or not the person is logged in on this device."""
    try:
        user = verification.confirm(token)
    except verification.LinkError as e:
        return render(request, "accounts/verify_result.html", {"error": str(e)}, status=400)
    messages.success(request, f"Email confirmed: {user.email}.")
    if request.user.is_authenticated and request.user.pk == user.pk:
        return redirect("dashboard")
    return redirect("login")


@login_required
def account_restricted(request):
    """What a suspended or banned user sees instead of the app."""
    if not request.user.is_restricted:
        return redirect("dashboard")
    return render(request, "accounts/restricted.html")


@role_required(User.Role.TUTOR)
def tutor_verification(request):
    """Tutors upload proof of grades and send their profile for staff review."""
    user = request.user
    form = ProofForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and request.POST.get("action") == "upload":
        if user.proofs.count() >= 5:
            messages.error(request, "You can upload up to 5 files. Remove one first.")
        elif form.is_valid():
            f = form.cleaned_data["file"]
            TutorProof.objects.create(tutor=user, file=f, original_name=request.FILES["file"].name[:200])
            messages.success(request, "File uploaded. Only TutorMatch staff can see it.")
            return redirect("tutor_verification")
        else:
            messages.error(request, "Please fix the highlighted fields.")
    elif request.method == "POST" and request.POST.get("action") == "submit":
        if user.tutor_status in (User.TutorStatus.CHANGES, User.TutorStatus.REVOKED, User.TutorStatus.PENDING):
            if not user.proofs.exists():
                messages.error(request, "Upload proof of your grades first.")
            else:
                user.tutor_status, user.tutor_submitted_at = User.TutorStatus.PENDING, timezone.now()
                user.save(update_fields=["tutor_status", "tutor_submitted_at"])
                messages.success(request, "Sent for review. We’ll notify you when staff have looked at it.")
            return redirect("tutor_verification")
    return render(request, "accounts/tutor_verification.html", {"form": form, "proofs": user.proofs.all()})


@role_required(User.Role.TUTOR)
@require_POST
def proof_delete(request, pk):
    proof = get_object_or_404(TutorProof, pk=pk, tutor=request.user)
    try:
        proof.file.delete(save=False)
    except Exception:
        pass
    proof.delete()
    messages.success(request, "File removed.")
    return redirect("tutor_verification")


@login_required
def proof_file(request, pk):
    """A proof file, for the tutor who uploaded it and for staff."""
    proof = get_object_or_404(TutorProof, pk=pk)
    if proof.tutor_id != request.user.pk and not request.user.is_staff:
        raise Http404
    return serve_private(proof.file)
