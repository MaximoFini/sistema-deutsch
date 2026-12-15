"""Pantallas contables (RC-02): libro diario, plan de cuentas, cuentas por rol, pendientes, asientos manuales,
centros de costo y fechas de cierre."""

from django.contrib import messages
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.utils.dateparse import parse_date
from django.views import View
from django.views.generic import FormView, ListView, TemplateView

from apps.accounts.mixins import PanelPermissionRequiredMixin
from apps.audit import services as audit

from . import services
from .forms import AccountForm, CostCenterForm, ManualEntryForm, SettingsForm
from .models import Account, AccountRole, CostCenter, JournalEntry, PendingAccountingEvent
from .services import AccountingError


def parse_date_or_none(value):
    """Fecha de un filtro; si viene mal escrita o imposible (2020-99-99) se ignora en vez de romper."""
    try:
        return parse_date(value) if value else None
    except ValueError:
        return None


class DisabledNoticeMixin:
    def get_context_data(self, **kwargs):
        return super().get_context_data(accounting_enabled=services.enabled(), **kwargs)


class LedgerView(DisabledNoticeMixin, PanelPermissionRequiredMixin, TemplateView):
    permission_required = "accounting.view_ledger"
    template_name = "accounting/ledger.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        qs = JournalEntry.objects.filter(is_template=False).prefetch_related(
            "lines__account", "lines__cost_center"
        )
        get = self.request.GET
        desde = parse_date_or_none(get.get("desde"))
        hasta = parse_date_or_none(get.get("hasta"))
        if desde:
            qs = qs.filter(date__gte=desde)
        if hasta:
            qs = qs.filter(date__lte=hasta)
        if get.get("q"):
            qs = qs.filter(description__icontains=get["q"])
        ctx["page"] = Paginator(qs, 30).get_page(get.get("page"))
        ctx["filters"] = get
        return ctx


class AccountListView(DisabledNoticeMixin, PanelPermissionRequiredMixin, ListView):
    permission_required = "accounting.view_ledger"
    template_name = "accounting/accounts.html"
    context_object_name = "accounts"
    queryset = Account.objects.select_related("parent").order_by("code")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["can_edit"] = self.request.user.has_perm("accounting.change_posting_rules")
        return ctx


class AccountFormView(PanelPermissionRequiredMixin, FormView):
    permission_required = "accounting.change_posting_rules"
    template_name = "accounting/account_form.html"
    form_class = AccountForm
    success_url = reverse_lazy("accounting:accounts")

    def get_object(self):
        pk = self.kwargs.get("pk")
        return get_object_or_404(Account, pk=pk) if pk else None

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["instance"] = self.get_object()
        return kwargs

    def get_context_data(self, **kwargs):
        return super().get_context_data(object=self.get_object(), **kwargs)

    def form_valid(self, form):
        account = form.save()
        audit.record(
            self.request.user,
            "accounting.account_changed",
            account,
            request=self.request,
            after={"cuenta": str(account)},
        )
        messages.success(self.request, f"Guardamos la cuenta {account}.")
        return super().form_valid(form)


class RolesView(PanelPermissionRequiredMixin, TemplateView):
    """«Configurar asientos automáticos»: qué cuenta usa cada rol."""

    permission_required = "accounting.change_posting_rules"
    template_name = "accounting/roles.html"

    def _accounts(self):
        return [a for a in Account.objects.filter(is_active=True).order_by("code") if a.is_postable]

    def get_context_data(self, **kwargs):
        roles = AccountRole.objects.select_related("account").order_by("role")
        return super().get_context_data(roles=roles, accounts=self._accounts(), **kwargs)

    def post(self, request):
        valid = {str(a.pk): a for a in self._accounts()}
        changed = {}
        for role in AccountRole.objects.select_related("account"):
            if f"role_{role.pk}" not in request.POST:
                continue  # solo se tocan los roles que vienen en el formulario
            raw = request.POST[f"role_{role.pk}"]
            new = valid.get(raw)
            if (new.pk if new else None) != role.account_id and (raw == "" or new):
                changed[role.role] = str(new) if new else "sin configurar"
                role.account = new
                role.save(update_fields=["account"])
        if changed:
            audit.record(request.user, "accounting.account_changed", None, request=request, after=changed)
            messages.success(
                request, f"Cambiamos {len(changed)} cuenta(s). Si hay asientos pendientes, reprocesalos."
            )
        return redirect("accounting:roles")


class PendingView(PanelPermissionRequiredMixin, TemplateView):
    permission_required = "accounting.reprocess_entries"
    template_name = "accounting/pending.html"

    def get_context_data(self, **kwargs):
        pending = PendingAccountingEvent.objects.filter(resolved_at__isnull=True)
        return super().get_context_data(pending=pending, **kwargs)

    def post(self, request):
        if request.POST.get("all") == "1":
            keys = None  # «Reprocesar todos»: botón aparte, nunca por omisión
        else:
            keys = request.POST.getlist("keys")
            if not keys:
                messages.warning(request, "No tildaste ningún asiento. Tildá los que quieras reprocesar o usá «Reprocesar todos».")
                return redirect("accounting:pending")
        report = services.reprocess(keys, user=request.user)
        messages.success(
            request, f"Registramos {report.posted} asiento(s); quedan {report.still_pending} pendientes."
        )
        return redirect("accounting:pending")


class ManualEntryView(PanelPermissionRequiredMixin, FormView):
    permission_required = "accounting.add_manual_entry"
    template_name = "accounting/manual_entry.html"
    form_class = ManualEntryForm
    success_url = reverse_lazy("accounting:ledger")

    def form_valid(self, form):
        d = form.cleaned_data
        try:
            services.create_manual_entry(
                on_date=d["date"], description=d["description"], lines=d["lines"], user=self.request.user,
                as_template=d["as_template"], request=self.request,
            )  # fmt: skip
        except AccountingError as exc:
            form.add_error(None, str(exc))
            return self.form_invalid(form)
        messages.success(self.request, "Cargamos el asiento.")
        return super().form_valid(form)


class ManualEntryDeleteView(PanelPermissionRequiredMixin, View):
    permission_required = "accounting.delete_manual_entry"
    http_method_names = ["post"]

    def post(self, request, pk):
        try:
            services.delete_manual_entry(
                get_object_or_404(JournalEntry, pk=pk), user=request.user, request=request
            )
            messages.success(request, "Borramos el asiento.")
        except AccountingError as exc:
            messages.error(request, str(exc))
        return redirect("accounting:ledger")


class CostCenterView(PanelPermissionRequiredMixin, FormView):
    permission_required = "accounting.manage_cost_centers"
    template_name = "accounting/cost_centers.html"
    form_class = CostCenterForm
    success_url = reverse_lazy("accounting:cost_centers")

    def get_context_data(self, **kwargs):
        return super().get_context_data(
            centers=CostCenter.objects.filter(parent__isnull=True).prefetch_related("items"), **kwargs
        )

    def form_valid(self, form):
        center = form.save()
        audit.record(
            self.request.user,
            "accounting.cost_center_changed",
            center,
            request=self.request,
            after={"nombre": str(center)},
        )
        messages.success(self.request, f"Guardamos {center}.")
        return super().form_valid(form)


class CostCenterDeleteView(PanelPermissionRequiredMixin, View):
    permission_required = "accounting.manage_cost_centers"
    http_method_names = ["post"]

    def post(self, request, pk):
        try:
            services.delete_cost_center(
                get_object_or_404(CostCenter, pk=pk), user=request.user, request=request
            )
            messages.success(request, "Borramos el centro de costo.")
        except AccountingError as exc:
            messages.error(request, str(exc))
        return redirect("accounting:cost_centers")


class SettingsView(PanelPermissionRequiredMixin, FormView):
    permission_required = "accounting.close_period"
    template_name = "accounting/settings.html"
    form_class = SettingsForm
    success_url = reverse_lazy("accounting:settings")

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["instance"] = services.get_settings()
        return kwargs

    def form_valid(self, form):
        before = {k: str(v) for k, v in form.initial.items()}
        form.save()
        audit.record(
            self.request.user, "accounting.settings_changed", form.instance, request=self.request, before=before,
            after={k: str(v) for k, v in form.cleaned_data.items()},
        )  # fmt: skip
        messages.success(self.request, "Guardamos las fechas.")
        return super().form_valid(form)
