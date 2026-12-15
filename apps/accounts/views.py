from django import forms
from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse, reverse_lazy
from django.utils.http import url_has_allowed_host_and_scheme
from django.views import View
from django.views.generic import FormView, ListView

from . import services, twofactor_views
from .forms import UserForm
from .mixins import PanelLoginRequiredMixin, PanelPermissionRequiredMixin
from .models import User, UserPreference, remember_preference

# ── Login y recuperación de contraseña (públicas) ─────────────────────────────


class LoginView(auth_views.LoginView):
    panel_access = "public"
    template_name = "accounts/login.html"
    redirect_authenticated_user = True

    def form_valid(self, form):
        user = form.get_user()
        if user.two_factor_enabled:  # RC-01: la sesión se abre recién con el código del email
            return twofactor_views.start(self.request, user, self.get_redirect_url())
        return super().form_valid(form)


class LogoutView(auth_views.LogoutView):
    panel_access = "public"


class PasswordResetView(auth_views.PasswordResetView):
    panel_access = "public"
    template_name = "accounts/password_reset.html"
    email_template_name = "accounts/email/password_reset.txt"
    subject_template_name = "accounts/email/password_reset_subject.txt"
    success_url = reverse_lazy("accounts:password_reset_done")
    MAX_PER_HOUR = 5  # por email: frena el bombardeo de correos a una persona

    def form_valid(self, form):
        import hashlib

        from django.core.cache import cache

        email = (form.cleaned_data.get("email") or "").strip().lower()
        key = "pwreset:" + hashlib.sha256(email.encode()).hexdigest()[:32]
        cache.add(key, 0, timeout=3600)
        try:
            count = cache.incr(key)
        except ValueError:
            count = 1
        if count > self.MAX_PER_HOUR:  # responde igual que siempre, pero no manda nada
            return redirect(self.success_url)
        return super().form_valid(form)


class PasswordResetDoneView(auth_views.PasswordResetDoneView):
    panel_access = "public"
    template_name = "accounts/password_reset_done.html"


class PasswordResetConfirmView(auth_views.PasswordResetConfirmView):
    panel_access = "public"
    template_name = "accounts/password_reset_confirm.html"
    success_url = reverse_lazy("accounts:password_reset_complete")


class PasswordResetCompleteView(auth_views.PasswordResetCompleteView):
    panel_access = "public"
    template_name = "accounts/password_reset_complete.html"


# ── Administración de usuarios ────────────────────────────────────────────────


class UserListView(PanelPermissionRequiredMixin, ListView):
    permission_required = "accounts.manage_users"
    template_name = "accounts/user_list.html"
    # Solo el equipo interno: las cuentas de clientes mayoristas se ven y administran desde Mayoristas.
    context_object_name = "users"

    def get_queryset(self):
        # Los super administradores de KEI no aparecen para el equipo de Deutsch.
        qs = User.objects.filter(customer_account__isnull=True).prefetch_related("groups")
        if not self.request.user.is_superuser:
            qs = qs.filter(is_superuser=False)
        return qs.order_by("-is_active", "full_name")


class UserFormView(PanelPermissionRequiredMixin, FormView):
    permission_required = "accounts.manage_users"
    template_name = "accounts/user_form.html"
    form_class = UserForm
    success_url = reverse_lazy("accounts:user_list")

    def get_object(self):
        pk = self.kwargs.get("pk")
        if not pk:
            return None
        qs = User.objects.all() if self.request.user.is_superuser else User.objects.filter(is_superuser=False)
        return get_object_or_404(qs, pk=pk)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["instance"] = self.get_object()
        return kwargs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["object"] = self.get_object()
        return ctx

    def form_valid(self, form):
        data = form.cleaned_data
        common = {
            "actor": self.request.user,
            "request": self.request,
            "full_name": data["full_name"],
            "email": data["email"],
            "role": data["role"],
            "extra": data["extra_permissions"],
            "denied": data["denied_permissions"],
            "rules": {
                "commission_pct": data["commission_pct"],
                "max_discount_pct": data["max_discount_pct"],
                "restricted_warehouses": data["restricted_warehouses"],
                "two_factor_enabled": data["two_factor_enabled"],
            },
        }
        user = self.get_object()
        if user:
            services.update_user(user=user, **common)
            messages.success(self.request, f"Usuario {user} actualizado.")
        else:
            user = services.create_user(**common)
            messages.success(
                self.request, f"Usuario {user} creado. Le enviamos un email para elegir su contraseña."
            )
        return super().form_valid(form)


class UserToggleActiveView(PanelPermissionRequiredMixin, View):
    permission_required = "accounts.manage_users"
    http_method_names = ["post"]

    def post(self, request, pk):
        qs = User.objects.all() if request.user.is_superuser else User.objects.filter(is_superuser=False)
        user = get_object_or_404(qs, pk=pk)
        if user == request.user:
            messages.error(request, "No podés desactivar tu propio usuario.")
        else:
            services.set_active(actor=request.user, request=request, user=user, active=not user.is_active)
            messages.success(request, f"Usuario {user} {'reactivado' if user.is_active else 'desactivado'}.")
        return redirect("accounts:user_list")


# ── Preferencias de pantalla y diseño nuevo (M10-04 / M10-05) ────────────────


class PreferenceForm(forms.ModelForm):
    class Meta:
        model = UserPreference
        fields = ["high_contrast", "text_size", "density", "shortcuts_enabled"]
        widgets = {"text_size": forms.RadioSelect, "density": forms.RadioSelect}
        help_texts = {
            "high_contrast": "Texto y bordes más oscuros (contraste 7:1). Útil con mucha luz o cansancio visual.",
            "text_size": "Agranda todo el panel, no solo el texto.",
            "density": "Cuánto alto tiene cada fila de las tablas.",
            "shortcuts_enabled": "Con «?» ves la lista. Nunca se activan mientras escribís en un campo.",
        }


def _safe_next(request, fallback="core:home"):
    target = request.POST.get("next") or request.GET.get("next") or ""
    if target and url_has_allowed_host_and_scheme(target, {request.get_host()}, request.is_secure()):
        return target
    return reverse(fallback)


class PreferencesView(PanelLoginRequiredMixin, FormView):
    """Cada usuario elige cómo ve el panel. Se guarda por usuario y se recuerda al volver a entrar."""

    template_name = "accounts/preferences.html"
    form_class = PreferenceForm

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["instance"] = UserPreference.objects.filter(user=self.request.user).first() or UserPreference(
            user=self.request.user
        )
        return kwargs

    def form_valid(self, form):
        pref = form.save()
        remember_preference(self.request.session, self.request.user, pref)
        messages.success(self.request, "Listo, guardamos tus preferencias de pantalla.")
        return redirect("accounts:preferences")


class WhatsNewSeenView(PanelLoginRequiredMixin, View):
    """«Entendido» en el aviso de «Qué cambió»: no se vuelve a mostrar (M10-06)."""

    http_method_names = ["post"]

    def post(self, request):
        pref, _ = UserPreference.objects.get_or_create(user=request.user)
        pref.whatsnew_seen = True
        pref.save(update_fields=["whatsnew_seen", "updated_at"])
        remember_preference(request.session, request.user, pref)
        return redirect(_safe_next(request))
