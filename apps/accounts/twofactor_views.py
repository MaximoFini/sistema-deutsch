from django.contrib import messages
from django.contrib.auth import login as auth_login
from django.http import HttpResponseRedirect
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views import View

from . import twofactor
from .models import User

PENDING_MAX_SECONDS = 15 * 60
RESEND_KEY = "two_factor_resend_at"
RESEND_COOLDOWN_SECONDS = 60


def start(request, user, next_url: str = "") -> HttpResponseRedirect:
    """Guarda el ingreso a medias y manda el código. La sesión no se abre hasta verificarlo."""
    request.session[twofactor.SESSION_KEY] = {
        "user": user.pk,
        "backend": user.backend,
        "next": next_url or "",
        "at": timezone.now().timestamp(),
    }
    try:
        twofactor.send_code(user)
    except twofactor.Locked:
        pass  # la pantalla de verificación muestra el bloqueo
    return redirect("accounts:two_factor")


class TwoFactorView(View):
    panel_access = "public"
    template_name = "accounts/two_factor.html"

    def _pending(self, request):
        data = request.session.get(twofactor.SESSION_KEY)
        if not data or timezone.now().timestamp() - data.get("at", 0) > PENDING_MAX_SECONDS:
            request.session.pop(twofactor.SESSION_KEY, None)
            return None, None
        user = User.objects.filter(pk=data["user"], is_active=True).first()
        return data, user

    def get(self, request):
        data, user = self._pending(request)
        if not user:
            return redirect("accounts:login")
        return render(
            request, self.template_name, {"locked_until": twofactor.lock_for(user), "email": user.email}
        )

    def post(self, request):
        data, user = self._pending(request)
        if not user:
            return redirect("accounts:login")
        if request.POST.get("resend"):
            now = timezone.now().timestamp()
            if now - request.session.get(RESEND_KEY, 0) < RESEND_COOLDOWN_SECONDS:
                messages.warning(request, "Esperá un minuto antes de pedir otro código.")
                return redirect("accounts:two_factor")
            request.session[RESEND_KEY] = now
            try:
                twofactor.send_code(user)
                messages.success(request, "Te mandamos un código nuevo.")
            except twofactor.Locked:
                pass
            return redirect("accounts:two_factor")
        try:
            ok = twofactor.verify_code(user, request.POST.get("code", ""))
        except twofactor.Locked:
            return render(
                request, self.template_name, {"locked_until": twofactor.lock_for(user), "email": user.email}
            )
        if not ok:
            ctx = {"locked_until": twofactor.lock_for(user), "email": user.email, "error": True}
            return render(request, self.template_name, ctx, status=200)
        request.session.pop(twofactor.SESSION_KEY, None)
        auth_login(request, user, backend=data["backend"])
        target = data.get("next") or ""
        if not (
            target and url_has_allowed_host_and_scheme(target, {request.get_host()}, request.is_secure())
        ):
            target = reverse("core:home")
        return redirect(target)
