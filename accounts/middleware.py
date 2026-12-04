from django.shortcuts import redirect
from django.urls import Resolver404, resolve

# Pages a signed-in user can still reach while their account is waiting on something (verification).
OPEN_PAGES = {"verify_email", "verify_resend", "verify_change", "verify_confirm", "logout", "landing"}
RESTRICTED_PAGES = {"account_restricted", "logout", "landing"}
OPEN_PREFIXES = ("/static/", "/media/", "/admin/")


class AccountGateMiddleware:
    """Suspended or banned users only see a page explaining why; users who haven't confirmed their email only see
    the "Check your email" page, whatever URL they open.

    This is the server-side enforcement: hiding links in templates is not enough.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated and not request.path.startswith(OPEN_PREFIXES):
            try:
                name = resolve(request.path_info).url_name
            except Resolver404:
                name = None
            if user.is_restricted and not user.is_exempt:
                if name not in RESTRICTED_PAGES:
                    return redirect("account_restricted")
            elif name not in OPEN_PAGES and user.needs_verification:
                return redirect("verify_email")
        return self.get_response(request)
