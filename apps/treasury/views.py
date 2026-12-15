"""Pantallas de tesorería (RC-11): cuentas, movimientos, transferencias, conceptos, medios de cobro, saldos,
extractos y conciliación."""

import csv
from datetime import datetime

from django.contrib import messages
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.utils.http import urlencode
from django.views.generic import FormView, ListView, TemplateView

from apps.accounts.mixins import PanelPermissionRequiredMixin
from apps.audit import services as audit
from apps.core.templatetags.ui import money as _money
from apps.purchasing.numbers import csv_cell, pk_int

from . import services, statements
from .forms import (
    AccountForm,
    ConceptForm,
    MovementForm,
    ReasonForm,
    StatementUploadForm,
    TransferForm,
)
from .models import (
    CollectionRule,
    Concept,
    FundsTransfer,
    Movement,
    StatementImport,
    StatementLine,
    TreasuryAccount,
)
from .services import TreasuryError

# Medios de cobro de un pago que pueden dejar plata en una cuenta (los de `sales.Payment.Method`).
COLLECTION_METHODS = [
    ("cash", "Efectivo"),
    ("transfer", "Transferencia"),
    ("mercadopago", "Mercado Pago"),
    ("other", "Otro"),
]


def _describe_movement(m) -> str:
    kind = "Ingreso" if m.direction == Movement.Direction.IN else "Egreso"
    text = f"{m.date:%d/%m/%Y} · {kind} de {_money(m.amount)} en {m.account}"
    return f"{text} · {m.description}" if m.description else text


def _date(value):
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


class AccountListView(PanelPermissionRequiredMixin, ListView):
    permission_required = "treasury.view_movement"
    template_name = "treasury/accounts.html"
    context_object_name = "accounts"
    queryset = TreasuryAccount.objects.order_by("kind", "name")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        saldos = services.balances()
        ctx["rows"] = [(a, saldos[a.pk]) for a in ctx["accounts"]]
        ctx["total"] = sum((s for a, s in ctx["rows"] if a.is_active), services.ZERO)
        return ctx


class AccountFormView(PanelPermissionRequiredMixin, FormView):
    permission_required = "treasury.manage_accounts"
    template_name = "treasury/account_form.html"
    form_class = AccountForm
    success_url = reverse_lazy("treasury:accounts")

    def get_object(self):
        pk = self.kwargs.get("pk")
        return get_object_or_404(TreasuryAccount, pk=pk) if pk else None

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["instance"] = self.get_object()
        return kwargs

    def get_context_data(self, **kwargs):
        return super().get_context_data(object=self.get_object(), **kwargs)

    def form_valid(self, form):
        creating = form.instance.pk is None
        was_active = True if creating else self.get_object().is_active
        account = form.save(commit=False)
        if creating:
            account.is_active = True
        try:
            services.apply_active_change(account, was_active)
        except TreasuryError as exc:
            form.add_error("is_active", str(exc))
            return self.form_invalid(form)
        account.save()
        audit.record(
            self.request.user,
            "treasury.account_created" if creating else "treasury.account_updated",
            account,
            request=self.request,
            after={"cuenta": str(account), "tipo": account.kind, "activa": account.is_active},
        )
        messages.success(self.request, f"Guardamos la cuenta «{account}».")
        return super().form_valid(form)


class MovementListView(PanelPermissionRequiredMixin, ListView):
    permission_required = "treasury.view_movement"
    template_name = "treasury/movements.html"
    context_object_name = "items"
    paginate_by = 50

    def filters(self):
        g = self.request.GET
        return {
            k: g.get(k, "").strip() for k in ("cuenta", "tipo", "concepto", "origen", "desde", "hasta", "q")
        }

    def get_queryset(self):
        f = self.filters()
        qs = Movement.objects.select_related("account", "concept", "created_by", "reversal", "statement_line")
        if (account_id := pk_int(f["cuenta"])) is not None:
            qs = qs.filter(account_id=account_id)
        if f["tipo"] in Movement.Direction.values:
            qs = qs.filter(direction=f["tipo"])
        if (concept_id := pk_int(f["concepto"])) is not None:
            qs = qs.filter(concept_id=concept_id)
        if f["origen"] in Movement.Origin.values:
            qs = qs.filter(origin=f["origen"])
        if _date(f["desde"]):
            qs = qs.filter(date__gte=_date(f["desde"]))
        if _date(f["hasta"]):
            qs = qs.filter(date__lte=_date(f["hasta"]))
        if f["q"]:
            qs = qs.filter(Q(description__icontains=f["q"]) | Q(reference__icontains=f["q"]))
        return qs.order_by("-date", "-id")

    def render_to_response(self, context, **kwargs):
        if self.request.GET.get("exportar") == "csv":
            return self.export()
        return super().render_to_response(context, **kwargs)

    def export(self):
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = 'attachment; filename="movimientos-tesoreria.csv"'
        response.write("﻿")
        writer = csv.writer(response, delimiter=";")
        writer.writerow(
            [
                "Fecha",
                "Cuenta",
                "Concepto",
                "Medio de pago",
                "Referencia",
                "Observaciones",
                "Origen",
                "Ingreso",
                "Egreso",
            ]
        )
        for m in self.get_queryset():
            writer.writerow(
                csv_cell(v)
                for v in [
                    m.date.isoformat(), m.account.name, str(m.concept or ""), m.get_method_display(), m.reference,
                    m.description, m.get_origin_display(),
                    str(m.amount) if m.direction == Movement.Direction.IN else "",
                    str(m.amount) if m.direction == Movement.Direction.OUT else "",
                ]
            )  # fmt: skip
        return response

    def _running(self, account):
        """Saldo acumulado después de cada movimiento de la cuenta (no depende de los otros filtros)."""
        running, out = account.opening_balance, {}
        for pk, direction, amount in (
            Movement.objects.filter(account=account)
            .order_by("date", "id")
            .values_list("id", "direction", "amount")
        ):
            running += amount if direction == Movement.Direction.IN else -amount
            out[pk] = running
        return out

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        f = self.filters()
        account = (
            TreasuryAccount.objects.filter(pk=pk_int(f["cuenta"])).first()
            if pk_int(f["cuenta"]) is not None
            else None
        )
        ctx.update(
            f=f,
            account=account,
            running=self._running(account) if account else {},
            accounts=TreasuryAccount.objects.order_by("name"),
            concepts=Concept.objects.order_by("name"),
            direction_choices=Movement.Direction.choices,
            origin_choices=Movement.Origin.choices,
            querystring=urlencode({k: v for k, v in f.items() if v}),
            show_opening=bool(account) and not any(v for k, v in f.items() if k != "cuenta"),
            can_revert=self.request.user.has_perm("treasury.revert_movement"),
        )
        return ctx


class MovementCreateView(PanelPermissionRequiredMixin, FormView):
    permission_required = "treasury.add_movement"
    template_name = "treasury/movement_form.html"
    form_class = MovementForm

    def get_initial(self):
        account = self.request.GET.get("cuenta", "")
        return {"account": pk_int(account)} if pk_int(account) is not None else {}

    def form_valid(self, form):
        data = form.cleaned_data
        try:
            movement = services.record_movement(
                data["account"], date=data["date"], direction=data["direction"], amount=data["amount"],
                concept=data["concept"], method=data["method"], reference=data["reference"],
                description=data["description"], user=self.request.user, request=self.request,
                counter_account_code=data["counter_account_code"],
            )  # fmt: skip
        except TreasuryError as exc:
            form.add_error(None, str(exc))
            return self.form_invalid(form)
        messages.success(self.request, f"Cargamos el movimiento en «{movement.account}».")
        return redirect(f"{reverse('treasury:movements')}?cuenta={movement.account_id}")


class MovementRevertView(PanelPermissionRequiredMixin, FormView):
    permission_required = "treasury.revert_movement"
    template_name = "treasury/revert_form.html"
    form_class = ReasonForm

    def get_object(self):
        return get_object_or_404(Movement.objects.select_related("account", "concept"), pk=self.kwargs["pk"])

    def get_context_data(self, **kwargs):
        obj = self.get_object()
        return super().get_context_data(
            title="Revertir movimiento",
            subject=_describe_movement(obj),
            back=reverse("treasury:movements"),
            **kwargs,
        )

    def form_valid(self, form):
        try:
            services.revert_movement(
                self.get_object(),
                reason=form.cleaned_data["reason"],
                user=self.request.user,
                request=self.request,
            )
        except TreasuryError as exc:
            form.add_error(None, str(exc))
            return self.form_invalid(form)
        messages.success(
            self.request, "Revertimos el movimiento: quedó el contramovimiento y el saldo como antes."
        )
        return redirect("treasury:movements")


class TransferListView(PanelPermissionRequiredMixin, ListView):
    permission_required = "treasury.view_movement"
    template_name = "treasury/transfers.html"
    context_object_name = "items"
    paginate_by = 50
    queryset = FundsTransfer.objects.select_related("from_account", "to_account")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["can_revert"] = self.request.user.has_perm("treasury.revert_movement")
        ctx["querystring"] = ""
        return ctx


class TransferCreateView(PanelPermissionRequiredMixin, FormView):
    permission_required = "treasury.add_fundstransfer"
    template_name = "treasury/transfer_form.html"
    form_class = TransferForm
    success_url = reverse_lazy("treasury:transfers")

    def form_valid(self, form):
        data = form.cleaned_data
        try:
            services.add_transfer(
                data["from_account"], data["to_account"], date=data["date"], amount=data["amount"],
                description=data["description"], user=self.request.user, request=self.request,
            )  # fmt: skip
        except TreasuryError as exc:
            form.add_error(None, str(exc))
            return self.form_invalid(form)
        messages.success(
            self.request, "Registramos la transferencia: egreso en el origen e ingreso en el destino."
        )
        return super().form_valid(form)


class TransferRevertView(PanelPermissionRequiredMixin, FormView):
    permission_required = "treasury.revert_movement"
    template_name = "treasury/revert_form.html"
    form_class = ReasonForm

    def get_object(self):
        return get_object_or_404(
            FundsTransfer.objects.select_related("from_account", "to_account"), pk=self.kwargs["pk"]
        )

    def get_context_data(self, **kwargs):
        t = self.get_object()
        return super().get_context_data(
            title="Revertir transferencia",
            subject=f"{t.date:%d/%m/%Y} · {_money(t.amount)} de {t.from_account} a {t.to_account}",
            back=reverse("treasury:transfers"),
            **kwargs,
        )

    def form_valid(self, form):
        try:
            services.revert_transfer(
                self.get_object(),
                reason=form.cleaned_data["reason"],
                user=self.request.user,
                request=self.request,
            )
        except TreasuryError as exc:
            form.add_error(None, str(exc))
            return self.form_invalid(form)
        messages.success(self.request, "Revertimos la transferencia en las dos cuentas.")
        return redirect("treasury:transfers")


class ConceptView(PanelPermissionRequiredMixin, TemplateView):
    permission_required = "treasury.manage_accounts"
    template_name = "treasury/concepts.html"

    def get_context_data(self, **kwargs):
        form = kwargs.pop("form", None) or ConceptForm()
        return super().get_context_data(concepts=Concept.objects.order_by("name"), form=form, **kwargs)

    def post(self, request):
        if "toggle" in request.POST:
            concept = get_object_or_404(Concept, pk=pk_int(request.POST["toggle"]), code__isnull=True)
            concept.is_active = not concept.is_active
            concept.save(update_fields=["is_active"])
            audit.record(
                request.user,
                "treasury.concept_changed",
                concept,
                request=request,
                after={"activo": concept.is_active},
            )
            state = "Activamos" if concept.is_active else "Desactivamos"
            messages.success(request, f"{state} el concepto «{concept}».")
            return redirect("treasury:concepts")
        form = ConceptForm(request.POST)
        if form.is_valid():
            concept = form.save()
            audit.record(
                request.user,
                "treasury.concept_changed",
                concept,
                request=request,
                after={"nombre": concept.name},
            )
            messages.success(request, f"Agregamos el concepto «{concept}».")
            return redirect("treasury:concepts")
        return self.render_to_response(self.get_context_data(form=form))


class CollectionRuleView(PanelPermissionRequiredMixin, TemplateView):
    """Qué cuenta recibe cada medio de cobro. Sin cuenta, el cobro no genera movimiento."""

    permission_required = "treasury.manage_accounts"
    template_name = "treasury/collection_rules.html"

    def get_context_data(self, **kwargs):
        rules = {r.method: r for r in CollectionRule.objects.filter(is_active=True)}
        rows = [
            (code, label, rules[code].account_id if code in rules else None)
            for code, label in COLLECTION_METHODS
        ]
        return super().get_context_data(
            rows=rows, accounts=TreasuryAccount.objects.filter(is_active=True), **kwargs
        )

    def post(self, request):
        valid = {str(a.pk): a for a in TreasuryAccount.objects.filter(is_active=True)}
        changed = {}
        for code, _label in COLLECTION_METHODS:
            if f"rule_{code}" not in request.POST:
                continue
            account = valid.get(request.POST[f"rule_{code}"])
            rule = CollectionRule.objects.filter(method=code).first()
            current = rule.account_id if rule and rule.is_active else None
            if (account.pk if account else None) == current:
                continue
            if account is None:
                rule.is_active = False
                rule.save(update_fields=["is_active"])
            elif rule:
                rule.account, rule.is_active = account, True
                rule.save()
            else:
                CollectionRule.objects.create(method=code, account=account)
            changed[code] = str(account) if account else "sin cuenta"
        if changed:
            audit.record(
                request.user, "treasury.collection_rules_changed", None, request=request, after=changed
            )
            messages.success(
                request, "Guardamos los medios de cobro. Rige para los cobros que se confirmen desde ahora."
            )
        return redirect("treasury:collection_rules")


class BalancesView(PanelPermissionRequiredMixin, TemplateView):
    """Saldos de liquidez entre dos fechas: por cuenta, saldo del comienzo, ingresos, egresos y saldo del cierre."""

    permission_required = "treasury.view_movement"
    template_name = "treasury/balances.html"

    def get_context_data(self, **kwargs):
        today = timezone.localdate()
        since = _date(self.request.GET.get("desde")) or today.replace(day=1)
        until = _date(self.request.GET.get("hasta")) or today
        swapped = since > until
        if swapped:  # «desde» posterior a «hasta»: se dan vuelta y se avisa en la pantalla
            since, until = until, since
        rows = services.liquidity(since, until)
        totals = {k: sum((r[k] for r in rows), services.ZERO) for k in ("start", "income", "expense", "end")}
        return super().get_context_data(
            rows=rows, totals=totals, since=since, until=until, swapped=swapped, **kwargs
        )


class StatementListView(PanelPermissionRequiredMixin, ListView):
    permission_required = "treasury.view_statementline"
    template_name = "treasury/statements.html"
    context_object_name = "items"
    paginate_by = 50
    queryset = StatementImport.objects.select_related("account", "created_by")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["querystring"] = ""
        ctx["can_import"] = self.request.user.has_perm("treasury.import_statement")
        return ctx


class StatementImportView(PanelPermissionRequiredMixin, FormView):
    """Dos pasos: «Revisar» lee y marca cada fila como OK o ERROR sin guardar; «Importar» graba solo si todo da OK."""

    permission_required = "treasury.import_statement"
    template_name = "treasury/statement_import.html"
    form_class = StatementUploadForm
    HOWTO = [
        "Un archivo CSV (lo exporta el banco o lo armás en Excel y lo guardás como CSV) con la primera fila de encabezados.",
        "Columnas obligatorias: Fecha (dd/mm/aaaa), Concepto e Importe. El importe va con signo: positivo es ingreso y negativo, egreso.",
        "Si el importe no lleva signo, agregá una columna Tipo con «ingreso» o «egreso». También sirve un extracto con columnas Débito y Crédito.",
        "Opcionales: Referencia, Categoría y Observaciones. Ejemplo: Fecha,Concepto,Referencia,Importe / 04/12/2026,Comisión mensual,CM-1204,-1200.00",
        "Si subís dos veces el mismo archivo, las líneas repetidas se omiten y no se duplica nada.",
    ]

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["howto"] = self.HOWTO
        if ctx.get("rows"):
            total, bad = len(ctx["rows"]), ctx["bad"]
            ctx["summary"] = f"Se leyeron {total} fila{'s' if total != 1 else ''}: " + (
                f"{bad} con error." if bad else "todas OK."
            )
        return ctx

    def post(self, request, *args, **kwargs):
        form = self.get_form()
        if not form.is_valid():
            return self.form_invalid(form)
        account = form.cleaned_data["account"]
        upload = form.cleaned_data["file"]
        try:
            if upload is not None:
                if upload.size > statements.MAX_BYTES:
                    raise statements.StatementError(
                        "El archivo pesa más de 1 MB. Dividilo por períodos y probá de nuevo."
                    )
                text, name = statements.decode(upload.read(statements.MAX_BYTES + 1)), upload.name
            else:
                text, name = form.cleaned_data["csv_text"], form.cleaned_data["file_name"] or "extracto.csv"
                if not text:
                    form.add_error("file", "Elegí el archivo CSV del extracto.")
                    return self.form_invalid(form)
            rows = statements.parse_statement(text)
            bad = sum(1 for r in rows if not r.ok)
            if "confirm" in request.POST and upload is None:
                if bad:
                    raise statements.StatementError(
                        "Hay filas con error: corregí el archivo y volvé a subirlo."
                    )
                imp = statements.import_statement(
                    account, text, file_name=name, user=request.user, request=request
                )
                messages.success(
                    request,
                    f"Importamos {imp.imported_rows} línea(s) nueva(s) y omitimos {imp.skipped_rows} que ya estaban.",
                )
                return redirect(f"{reverse('treasury:reconcile')}?cuenta={account.pk}")
        except TreasuryError as exc:
            form.add_error(None, str(exc))
            return self.form_invalid(form)
        return self.render_to_response(
            self.get_context_data(
                form=form, rows=rows, bad=bad, csv_text=text, file_name=name, account=account
            )
        )


class ReconcileView(PanelPermissionRequiredMixin, TemplateView):
    permission_required = "treasury.reconcile_statement"
    template_name = "treasury/reconcile.html"
    HOWTO = [
        "Una línea del extracto se concilia con un movimiento del sistema del mismo importe y hasta 3 días de diferencia.",
        "«Conciliar los pares seguros» concilia solo las líneas que tienen un único candidato de los dos lados.",
        "Lo que está en el banco y no en el sistema (comisiones, impuestos) se crea desde la línea, con «Crear el movimiento desde esta línea».",
        "Si te equivocaste, «Desconciliar» deja la línea y el movimiento como estaban.",
    ]

    def get_account(self):
        raw = self.request.GET.get("cuenta") or self.request.POST.get("cuenta") or ""
        return TreasuryAccount.objects.filter(pk=pk_int(raw)).first() if pk_int(raw) is not None else None

    def get_context_data(self, **kwargs):
        account = self.get_account()
        accounts = TreasuryAccount.objects.exclude(kind=TreasuryAccount.Kind.CASH).order_by("name")
        data = statements.overview(account) if account else {"lines": [], "movements": [], "reconciled": 0}
        done = (
            StatementLine.objects.filter(account=account, movement__isnull=False)
            .select_related("movement")
            .order_by("-reconciled_at")[:30]
            if account
            else []
        )
        return super().get_context_data(
            account=account, accounts=accounts, concepts=Concept.objects.filter(is_active=True, code__isnull=True),
            done=done, howto=self.HOWTO, **data, **kwargs,
        )  # fmt: skip

    def post(self, request):
        account = self.get_account()
        if account is None:
            return redirect("treasury:reconcile")
        action = request.POST.get("action", "")
        user = request.user
        try:
            if action == "auto":
                done = statements.auto_reconcile(account, user=user, request=request)
                messages.success(
                    request,
                    f"Conciliamos {done} línea(s) sin ambigüedad."
                    if done
                    else "No había pares seguros para conciliar.",
                )
            else:
                line = get_object_or_404(StatementLine, pk=pk_int(request.POST.get("line")), account=account)
                if action == "match":
                    movement = get_object_or_404(
                        Movement, pk=pk_int(request.POST.get("movement")), account=account
                    )
                    statements.reconcile(line, movement, user=user, request=request)
                    messages.success(request, "Conciliamos la línea con el movimiento.")
                elif action == "unmatch":
                    statements.unreconcile(line, user=user, request=request)
                    messages.success(request, "Desconciliamos la línea.")
                elif action == "create":
                    concept = Concept.objects.filter(
                        pk=pk_int(request.POST.get("concept")), is_active=True
                    ).first()
                    statements.movement_from_line(line, concept=concept, user=user, request=request)
                    messages.success(request, "Creamos el movimiento desde el extracto y quedó conciliado.")
        except TreasuryError as exc:
            messages.error(request, str(exc))
        return redirect(f"{reverse('treasury:reconcile')}?cuenta={account.pk}")
