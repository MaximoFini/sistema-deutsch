"""Panel de plataforma de KEI Software: solo para el equipo de la empresa de software (superusuarios)."""

from django.contrib import messages
from django.contrib.auth.models import Group
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import FormView, TemplateView

from apps.accounts import services as account_services
from apps.accounts.mixins import PanelPermissionRequiredMixin
from apps.accounts.models import User
from apps.audit import services as audit
from apps.core import db

from . import services
from .forms import KEI_ROLE, PlatformUserForm


class PlatformMixin(PanelPermissionRequiredMixin):
    permission_required = "accounts.platform_admin"


class DashboardView(PlatformMixin, TemplateView):
    template_name = "kei/dashboard.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["snap"] = services.snapshot()
        return ctx


class MaintenanceView(PlatformMixin, View):
    http_method_names = ["post"]

    def post(self, request):
        db.refresh_statistics()
        audit.record(request.user, "platform.analyze", None, request=request)
        messages.success(request, "Listo: se actualizaron las estadísticas de la base de datos.")
        return redirect("kei:dashboard")


class UserListView(PlatformMixin, TemplateView):
    template_name = "kei/users.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["users"] = (
            User.objects.filter(customer_account__isnull=True)
            .prefetch_related("groups")
            .order_by("-is_superuser", "-is_active", "full_name")
        )
        return ctx


class UserCreateView(PlatformMixin, FormView):
    template_name = "kei/user_form.html"
    form_class = PlatformUserForm
    success_url = reverse_lazy("kei:users")

    def form_valid(self, form):
        data = form.cleaned_data
        if data["role"] == KEI_ROLE:
            user = User.objects.create_user(
                email=data["email"],
                full_name=data["full_name"],
                is_staff=True,
                is_superuser=True,
                two_factor_enabled=data["two_factor_enabled"],
            )
            audit.record(
                self.request.user,
                "platform.kei_user_created",
                user,
                after={"email": user.email, "full_name": user.full_name, "superuser": True},
                request=self.request,
            )
        else:
            role = get_object_or_404(Group, pk=int(data["role"]))
            user = account_services.create_user(
                actor=self.request.user,
                request=self.request,
                full_name=data["full_name"],
                email=data["email"],
                role=role,
                rules={
                    "commission_pct": 0,
                    "max_discount_pct": None,
                    "restricted_warehouses": [],
                    "two_factor_enabled": data["two_factor_enabled"],
                },
            )
        # Se muestra el enlace en pantalla: si el correo todavía no está configurado, igual se puede entregar.
        url = services.access_link(user, self.request)
        audit.record(
            self.request.user,
            "platform.access_link_generated",
            user,
            after={"email": user.email},
            request=self.request,
        )
        return render(
            self.request,
            "kei/access_link.html",
            {"target": user, "url": url, "hours": services.link_hours(), "created": True},
        )


class AccessLinkView(PlatformMixin, View):
    """Genera un enlace nuevo para que la persona elija su contraseña (olvidó la suya o no le llegó el email)."""

    http_method_names = ["post"]

    def post(self, request, pk):
        user = get_object_or_404(User, pk=pk, customer_account__isnull=True)
        mode = request.POST.get("modo", "enlace")
        if mode == "email":
            sent = account_services.send_set_password_email(user, request)
            audit.record(
                request.user, "platform.invitation_sent", user, after={"sent": sent}, request=request
            )
            if sent:
                messages.success(request, f"Le mandamos a {user.email} un email para elegir su contraseña.")
            else:
                messages.error(
                    request,
                    "No se pudo enviar el email (el correo todavía no está configurado). "
                    "Generá el enlace y entregáselo en mano.",
                )
            return redirect("kei:users")
        url = services.access_link(user, request)
        audit.record(
            request.user, "platform.access_link_generated", user, after={"email": user.email}, request=request
        )
        return render(
            request,
            "kei/access_link.html",
            {"target": user, "url": url, "hours": services.link_hours(), "created": False},
        )


class UserToggleView(PlatformMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk):
        user = get_object_or_404(User, pk=pk, customer_account__isnull=True)
        if user == request.user:
            messages.error(request, "No podés desactivar tu propio usuario.")
        elif (
            user.is_superuser
            and user.is_active
            and User.objects.filter(is_superuser=True, is_active=True).count() <= 1
        ):
            messages.error(request, "Es el único super administrador activo: no se puede desactivar.")
        else:
            account_services.set_active(
                actor=request.user, request=request, user=user, active=not user.is_active
            )
            messages.success(request, f"Usuario {user} {'reactivado' if user.is_active else 'desactivado'}.")
        return redirect("kei:users")
