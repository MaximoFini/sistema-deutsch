"""Pantallas de compras (RC-09): proveedores, categorías, comprobantes de compra e historial."""

import csv
import re
from datetime import datetime, timedelta
from decimal import Decimal

from django import forms
from django.contrib import messages
from django.db.models import Q
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import content_disposition_header, urlencode
from django.views import View
from django.views.generic import ListView, TemplateView

from apps.accounts.mixins import PanelPermissionRequiredMixin
from apps.audit import services as audit
from apps.catalog.models import Variant
from apps.core import sources
from apps.customers import padron
from apps.pricing import services as pricing

from . import orders as order_services
from . import services, suppliers
from .constants import DOC_LABELS, PROVINCES, RUBROS, VAT_RATES
from .forms import CategoryForm, PurchaseForm, SupplierForm, SupplierImportForm
from .models import Purchase, PurchaseCategory, PurchaseLine, Supplier
from .numbers import ArDecimalField as DecimalText
from .numbers import csv_cell, pk_int
from .numbers import parse_ar as parse_decimal
from .services import LineInput, PurchaseError

PADRON_TO_FORM = {
    "legal_name": "legal_name",
    "trade_name": "trade_name",
    "vat_condition": "vat_condition",
    "street": "street",
    "city": "city",
    "province": "province",
    "postal_code": "postal_code",
}


def _date(value):
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


def _digits(text: str) -> str:
    """Si lo buscado parece un CUIT o DNI (solo números, guiones o puntos), esos dígitos; si no, vacío."""
    cleaned = re.sub(r"[\s.\-]", "", text or "")
    return cleaned if cleaned.isdigit() else ""


def _csv_response(name: str, rows) -> HttpResponse:
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{name}.csv"'
    response.write("﻿")  # Excel abre bien los acentos
    writer = csv.writer(response, delimiter=";")
    for row in rows:
        writer.writerow([csv_cell(v) for v in row])
    return response


def _num(value) -> str:
    return f"{Decimal(value):.2f}".replace(".", ",")


# ── Proveedores ──────────────────────────────────────────────────────────────


class SupplierListView(PanelPermissionRequiredMixin, ListView):
    permission_required = "purchasing.view_supplier"
    template_name = "purchasing/supplier_list.html"
    context_object_name = "items"
    paginate_by = 50

    def filters(self):
        g = self.request.GET
        return {k: g.get(k, "").strip() for k in ("q", "estado", "iva", "provincia")}

    def get_queryset(self):
        f = self.filters()
        qs = Supplier.objects.all()
        if f["q"]:
            digits = _digits(f["q"])
            cond = (
                Q(legal_name__icontains=f["q"])
                | Q(trade_name__icontains=f["q"])
                | Q(internal_code__icontains=f["q"])
            )
            if digits:
                cond |= Q(tax_id__contains=digits)
            qs = qs.filter(cond)
        if f["estado"] == "activos":
            qs = qs.filter(is_active=True)
        elif f["estado"] == "inactivos":
            qs = qs.filter(is_active=False)
        if f["iva"] in Supplier.VatCondition.values:
            qs = qs.filter(vat_condition=f["iva"])
        if f["provincia"] in PROVINCES:
            qs = qs.filter(province=f["provincia"])
        return qs

    def render_to_response(self, context, **kwargs):
        if self.request.GET.get("exportar") == "csv":
            return _csv_response("proveedores", suppliers.export_rows(self.get_queryset()))
        return super().render_to_response(context, **kwargs)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        f = self.filters()
        ctx.update(
            f=f,
            vat_choices=Supplier.VatCondition.choices,
            provinces=PROVINCES,
            querystring=urlencode({k: v for k, v in f.items() if v}),
            can_add=self.request.user.has_perm("purchasing.add_supplier"),
            can_import=self.request.user.has_perm("purchasing.import_suppliers"),
        )
        return ctx


class SupplierFormView(PanelPermissionRequiredMixin, View):
    permission_required = "purchasing.add_supplier"
    template = "purchasing/supplier_form.html"

    def dispatch(self, request, *args, **kwargs):
        self.supplier = get_object_or_404(Supplier, pk=kwargs["pk"]) if "pk" in kwargs else None
        return super().dispatch(request, *args, **kwargs)

    def has_permission(self):
        if self.supplier is not None:
            return self.request.user.has_perm("purchasing.change_supplier")
        return super().has_permission()

    def get(self, request, pk=None):
        return render(
            request, self.template, {"form": SupplierForm(instance=self.supplier), "supplier": self.supplier}
        )

    def post(self, request, pk=None):
        if "consultar_arca" in request.POST:
            result = padron.lookup(request.POST.get("tax_id", ""))
            initial = {k: v for k, v in request.POST.items() if k != "csrfmiddlewaretoken"}
            if result.found:
                for source, target in PADRON_TO_FORM.items():
                    if result.data.get(source):
                        initial[target] = result.data[source]
                messages.success(request, result.message)
            else:
                messages.warning(request, result.message)
            form = SupplierForm(initial=initial, instance=self.supplier)
            return render(request, self.template, {"form": form, "supplier": self.supplier})
        form = SupplierForm(request.POST, instance=self.supplier)
        if not form.is_valid():
            return render(request, self.template, {"form": form, "supplier": self.supplier}, status=400)
        creating = self.supplier is None
        before = (
            None
            if creating
            else {f: str(getattr(self.supplier, f)) for f in form.changed_data if hasattr(self.supplier, f)}
        )
        supplier = form.save()
        audit.record(
            request.user, "purchasing.supplier_created" if creating else "purchasing.supplier_updated", supplier,
            request=request, before=before, after={f: str(form.cleaned_data.get(f)) for f in form.changed_data},
        )  # fmt: skip
        messages.success(request, f"Guardamos al proveedor «{supplier}».")
        return redirect("purchasing:supplier_detail", pk=supplier.pk)


class SupplierDetailView(PanelPermissionRequiredMixin, TemplateView):
    permission_required = "purchasing.view_supplier"
    template_name = "purchasing/supplier_detail.html"

    def get_context_data(self, **kwargs):
        supplier = get_object_or_404(Supplier, pk=self.kwargs["pk"])
        user = self.request.user
        purchases = supplier.purchases.order_by("-accounting_date", "-id")[:10]
        return super().get_context_data(
            supplier=supplier,
            balance=services.supplier_balance(supplier),
            statement=services.supplier_statement(supplier, limit=30),
            purchases=purchases,
            can_edit=user.has_perm("purchasing.change_supplier"),
            can_delete=user.has_perm("purchasing.delete_supplier")
            and not supplier.purchases.exists()
            and not supplier.orders.exists(),
            can_buy=user.has_perm("purchasing.add_purchase"),
            **kwargs,
        )


class SupplierDeleteView(PanelPermissionRequiredMixin, View):
    permission_required = "purchasing.delete_supplier"
    http_method_names = ["post"]

    def post(self, request, pk):
        supplier = get_object_or_404(Supplier, pk=pk)
        if supplier.purchases.exists() or supplier.orders.exists():
            messages.error(
                request,
                "El proveedor tiene compras u órdenes: no se borra. Si ya no lo usás, desmarcalo como activo.",
            )
            return redirect("purchasing:supplier_detail", pk=pk)
        audit.record(
            request.user, "purchasing.supplier_deleted", supplier, request=request,
            before={"proveedor": str(supplier), "documento": supplier.tax_id},
        )  # fmt: skip
        name = str(supplier)
        supplier.delete()
        messages.success(request, f"Borramos al proveedor «{name}».")
        return redirect("purchasing:suppliers")


class SupplierImportView(PanelPermissionRequiredMixin, View):
    permission_required = "purchasing.import_suppliers"
    template = "purchasing/supplier_import.html"

    HOWTO = [
        "Una fila por proveedor; la primera fila lleva los nombres de las columnas.",
        "Obligatorias: «Razón social» y «Documento» (CUIT con 11 dígitos o DNI).",
        "Opcionales: Condición de IVA, Provincia, Plazo de pago (1, 7, 10, 15, 20, 30, 45, 60 o 90), Email, Teléfono, Código, Etiquetas (separadas con |) y Saldo inicial.",
        "Si una sola fila tiene error no se importa ninguna: corregís el archivo y lo subís de nuevo.",
    ]

    def ctx(self, **extra):
        return {"form": SupplierImportForm(), "howto": self.HOWTO, **extra}

    def get(self, request):
        return render(request, self.template, self.ctx())

    def post(self, request):
        confirm = request.POST.get("confirm") == "1"
        try:
            if confirm:
                text = request.POST.get("csv_text", "")
            else:
                form = SupplierImportForm(request.POST, request.FILES)
                if not form.is_valid():
                    return render(request, self.template, self.ctx(form=form), status=400)
                upload = form.cleaned_data["file"]
                if upload.size > suppliers.MAX_BYTES:
                    raise suppliers.SupplierImportError("El archivo pesa demasiado: dividilo en partes.")
                text = suppliers.decode(upload.read(suppliers.MAX_BYTES + 1))
            rows = suppliers.parse(text)
            bad = [r for r in rows if not r.ok]
            if confirm and not bad:
                count = suppliers.import_rows(rows, user=request.user, request=request)
                messages.success(request, f"Importamos {count} proveedor{'es' if count != 1 else ''}.")
                return redirect("purchasing:suppliers")
        except suppliers.SupplierImportError as exc:
            messages.error(request, str(exc))
            return render(request, self.template, self.ctx(), status=400)
        summary = (
            f"{len(bad)} de {len(rows)} filas tienen error."
            if bad
            else f"{len(rows)} filas listas para importar."
        )
        return render(request, self.template, self.ctx(rows=rows, bad=bad, summary=summary, csv_text=text))


# ── Categorías de compra ─────────────────────────────────────────────────────


class CategoryView(PanelPermissionRequiredMixin, View):
    permission_required = "purchasing.manage_purchase_categories"
    template = "purchasing/categories.html"

    def ctx(self, form=None):
        return {"categories": PurchaseCategory.objects.all(), "form": form or CategoryForm()}

    def get(self, request):
        return render(request, self.template, self.ctx())

    def post(self, request):
        if (toggle_id := pk_int(request.POST.get("toggle"))) is not None:
            cat = get_object_or_404(PurchaseCategory, pk=toggle_id)
            cat.is_active = not cat.is_active
            cat.save(update_fields=["is_active"])
            audit.record(
                request.user,
                "purchasing.category_changed",
                cat,
                request=request,
                after={"activa": cat.is_active},
            )
            messages.success(
                request, f"{'Activamos' if cat.is_active else 'Desactivamos'} la categoría «{cat}»."
            )
            return redirect("purchasing:categories")
        form = CategoryForm(request.POST)
        if not form.is_valid():
            return render(request, self.template, self.ctx(form), status=400)
        cat = form.save()
        audit.record(
            request.user, "purchasing.category_changed", cat, request=request, after={"nombre": cat.name}
        )
        messages.success(request, f"Creamos la categoría «{cat}».")
        return redirect("purchasing:categories")


# ── Comprobantes de compra ───────────────────────────────────────────────────

EXPORT_HEADER = [
    "Fecha contable", "Fecha de emisión", "Comprobante", "Proveedor", "Documento", "Moneda", "Tipo de cambio",
    "Neto gravado", "IVA", "No gravado", "Exento", "Percepciones", "Descuento global", "Total", "Estado",
]  # fmt: skip


class PurchaseListView(PanelPermissionRequiredMixin, ListView):
    permission_required = "purchasing.view_purchase"
    template_name = "purchasing/purchase_list.html"
    context_object_name = "items"
    paginate_by = 50

    def filters(self):
        g = self.request.GET
        return {k: g.get(k, "").strip() for k in ("q", "proveedor", "periodo", "desde", "hasta", "estado")}

    def get_queryset(self):
        f = self.filters()
        qs = Purchase.objects.select_related("supplier")
        if f["q"]:
            qs = qs.filter(
                Q(number__icontains=f["q"])
                | Q(supplier__legal_name__icontains=f["q"])
                | Q(supplier__trade_name__icontains=f["q"])
                | (Q(supplier__tax_id__icontains=_digits(f["q"])) if _digits(f["q"]) else Q(pk__in=[]))
            )
        if (sid := pk_int(f["proveedor"])) is not None:
            qs = qs.filter(supplier_id=sid)
        if f["estado"] in Purchase.Status.values:
            qs = qs.filter(status=f["estado"])
        desde, hasta = _date(f["desde"]), _date(f["hasta"])
        if desde is None and (days := pk_int(f["periodo"])) is not None and days <= 36500:
            desde = timezone.localdate() - timedelta(days=days)
        if desde:
            qs = qs.filter(accounting_date__gte=desde)
        if hasta:
            qs = qs.filter(accounting_date__lte=hasta)
        return qs

    def render_to_response(self, context, **kwargs):
        if self.request.GET.get("exportar") == "csv":
            return self.export()
        return super().render_to_response(context, **kwargs)

    def export(self):
        def rows():
            yield EXPORT_HEADER
            for p in self.get_queryset():
                yield [
                    p.accounting_date.isoformat(), p.issued_on.isoformat(), f"{p.short_label} {p.number}",
                    p.supplier.legal_name, p.supplier.tax_id, p.currency, _num(p.exchange_rate),
                    _num(p.taxed_total), _num(p.vat_amount), _num(p.untaxed), _num(p.exempt),
                    _num(p.perceptions_total), _num(p.global_discount), _num(p.total), p.get_status_display(),
                ]  # fmt: skip

        return _csv_response("compras", rows())

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        f = self.filters()
        ctx.update(
            f=f,
            suppliers=Supplier.objects.order_by("legal_name"),
            querystring=urlencode({k: v for k, v in f.items() if v}),
            can_add=self.request.user.has_perm("purchasing.add_purchase"),
            status_choices=Purchase.Status.choices,
            filtered=any(f.values()),
        )
        return ctx


class PurchaseDetailView(PanelPermissionRequiredMixin, TemplateView):
    permission_required = "purchasing.view_purchase"
    template_name = "purchasing/purchase_detail.html"

    def get_context_data(self, **kwargs):
        purchase = get_object_or_404(
            Purchase.objects.select_related("supplier", "warehouse", "category", "order"),
            pk=self.kwargs["pk"],
        )
        user = self.request.user
        return super().get_context_data(
            purchase=purchase,
            lines=purchase.lines.select_related("variant"),
            iibb=purchase.iibb.all(),
            can_edit=user.has_perm("purchasing.change_purchase") and not purchase.is_voided,
            can_void=user.has_perm("purchasing.void_purchase") and not purchase.is_voided,
            can_delete=user.has_perm("purchasing.void_purchase") and services.can_delete(purchase),
            can_add=user.has_perm("purchasing.add_purchase"),
            stock_here=services.stock_managed_here(),
            **kwargs,
        )


class PurchaseAttachmentView(PanelPermissionRequiredMixin, View):
    permission_required = "purchasing.view_purchase"

    def get(self, request, pk):
        purchase = get_object_or_404(Purchase, pk=pk)
        if not purchase.attachment:
            raise Http404("La compra no tiene adjunto.")
        try:
            handle = purchase.attachment.open("rb")
        except (FileNotFoundError, OSError) as exc:
            raise Http404("No encontramos el archivo.") from exc
        name = purchase.attachment_name or "comprobante"
        ctype = (
            "application/pdf"
            if name.lower().endswith(".pdf")
            else ("image/png" if name.lower().endswith(".png") else "image/jpeg")
        )
        response = FileResponse(handle, content_type=ctype)
        response["Content-Disposition"] = content_disposition_header(False, name)
        response["X-Content-Type-Options"] = "nosniff"
        response["Content-Security-Policy"] = "sandbox"
        response["Cache-Control"] = "private, no-store"
        return response


def _dec(text, label, default=None):
    text = str(text or "").strip()
    if not text:
        return default
    try:
        return parse_decimal(text, label)
    except forms.ValidationError as exc:
        raise PurchaseError(exc.messages[0]) from None


LINE_KEYS = (
    "variant_id",
    "description",
    "quantity",
    "unit_cost",
    "bonus",
    "d1",
    "d2",
    "d3",
    "vat",
    "order_line_id",
)


def parse_lines(post) -> list[LineInput]:
    """Líneas de la compra: listas paralelas del formulario."""
    lines = []
    cols = [post.getlist(k) for k in LINE_KEYS]
    for n, row in enumerate(zip(*cols, strict=False), start=1):
        vid, desc, qty, cost, bonus, d1, d2, d3, vat, oline = row
        if not (vid or desc.strip() or str(cost).strip()):
            continue
        variant = None
        if vid:
            variant = (
                Variant.objects.select_related("product").filter(pk=pk_int(vid)).first()
                if pk_int(vid) is not None
                else None
            )
            if variant is None:
                raise PurchaseError(
                    f"Línea {n}: el producto ya no está en el catálogo. Sacalo y buscalo de nuevo."
                )
        order_line = None
        if oline:
            from .models import PurchaseOrderLine

            order_line = (
                PurchaseOrderLine.objects.filter(pk=pk_int(oline)).first() if pk_int(oline) is not None else None
            )
        lines.append(
            LineInput(
                variant=variant, description=desc.strip(),
                quantity=_dec(qty, f"Línea {n}: la cantidad", Decimal(0)),
                unit_cost=_dec(cost, f"Línea {n}: el costo", Decimal(0)),
                bonus_pct=_dec(bonus, f"Línea {n}: la bonificación", Decimal(0)),
                discount_1=_dec(d1, f"Línea {n}: D1", Decimal(0)),
                discount_2=_dec(d2, f"Línea {n}: D2", Decimal(0)),
                discount_3=_dec(d3, f"Línea {n}: D3", Decimal(0)),
                vat_rate=_dec(vat, f"Línea {n}: el IVA", Decimal(21)),
                order_line=order_line,
            )
        )  # fmt: skip
    return lines


def parse_iibb(post) -> list[tuple[str, Decimal]]:
    out = []
    for j, a in zip(post.getlist("iibb_jurisdiction"), post.getlist("iibb_amount"), strict=False):
        if not j and not a.strip():
            continue
        if not j:
            raise PurchaseError("Una percepción de IIBB no tiene jurisdicción.")
        out.append((j, _dec(a, f"El importe de IIBB de {j}", Decimal(0))))
    return out


def _fmt(value) -> str:
    if value in (None, ""):
        return ""
    text = f"{Decimal(value):.2f}"
    if text.endswith(".00"):
        text = text[:-3]
    return text.replace(".", ",")


def _fmt_qty(value) -> str:
    text = f"{Decimal(value):f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text.replace(".", ",")


class PurchaseFormView(PanelPermissionRequiredMixin, View):
    """Alta, edición y duplicado. «Calcular» arma IVA y totales sin guardar; «Guardar» valida todo de nuevo."""

    permission_required = "purchasing.add_purchase"
    template = "purchasing/purchase_form.html"

    def dispatch(self, request, *args, **kwargs):
        self.purchase = (
            get_object_or_404(Purchase.objects.select_related("supplier"), pk=kwargs["pk"])
            if "pk" in kwargs
            else None
        )
        return super().dispatch(request, *args, **kwargs)

    def has_permission(self):
        if self.purchase is not None:
            return self.request.user.has_perm("purchasing.change_purchase")
        return super().has_permission()

    # --- datos iniciales -------------------------------------------------
    def initial_from(self, purchase, *, duplicate=False):
        init = {
            "supplier": purchase.supplier_id, "doc_type": purchase.doc_type,
            "number": "" if duplicate else purchase.number,
            "issued_on": timezone.localdate() if duplicate else purchase.issued_on,
            "accounting_date": timezone.localdate() if duplicate else purchase.accounting_date,
            "due_1": None if duplicate else purchase.due_1, "due_2": None if duplicate else purchase.due_2,
            "currency": purchase.currency, "exchange_rate": _fmt(purchase.exchange_rate) or "1",
            "rubro": purchase.rubro, "category": purchase.category_id, "notes": purchase.notes,
            "warehouse": purchase.warehouse_id, "discount_mode": purchase.discount_mode,
        }  # fmt: skip
        for name in (
            "taxed_2_5", "taxed_5", "taxed_10_5", "taxed_21", "taxed_27", "untaxed", "exempt", "undiscriminated",
            "global_discount", "vat_perception", "rg5329", "national_tax", "municipal_tax", "internal_tax", "other_tax",
        ):  # fmt: skip
            init[name] = _fmt(getattr(purchase, name))
        init["vat_amount"] = "" if duplicate else _fmt(purchase.vat_amount)
        return init

    def lines_from(self, purchase):
        return [
            {
                "variant_id": ln.variant_id or "", "description": ln.description, "quantity": _fmt_qty(ln.quantity),
                "unit_cost": _fmt(ln.unit_cost), "bonus": _fmt(ln.bonus_pct), "d1": _fmt(ln.discount_1),
                "d2": _fmt(ln.discount_2), "d3": _fmt(ln.discount_3), "vat": f"{ln.vat_rate:g}",
                "order_line_id": ln.order_line_id or "",
            }
            for ln in purchase.lines.all()
        ]  # fmt: skip

    def lines_from_post(self, post):
        out = []
        for row in zip(*(post.getlist(k) for k in LINE_KEYS), strict=False):
            if any(row[:2]) or row[3]:
                out.append(dict(zip(LINE_KEYS, row, strict=True)))
        return out

    def iibb_from_post(self, post):
        return [
            {"jurisdiction": j, "amount": a}
            for j, a in zip(post.getlist("iibb_jurisdiction"), post.getlist("iibb_amount"), strict=False)
            if j or a.strip()
        ]

    def context(self, form, *, lines, iibb, mode, preview=None, errors=(), order=None, limited=False):
        supplier = None
        if form.is_bound:
            raw = form["supplier"].value()
            supplier = Supplier.objects.filter(pk=pk_int(raw)).first() if pk_int(raw) is not None else None
        elif self.purchase is not None:
            supplier = self.purchase.supplier
        type_map = {
            str(s.pk): [c for c, _ in services.offered_types(s)] for s in form.fields["supplier"].queryset
        }
        doc_type = form["doc_type"].value() if form.is_bound or form.initial.get("doc_type") else ""
        company_types = {c: services.discriminates(c) for c in DOC_LABELS}
        return {
            "form": form, "purchase": self.purchase, "lines": lines, "iibb": iibb, "mode": mode,
            "preview": preview, "errors": list(errors), "order": order, "limited": limited,
            "type_map": type_map, "disc_map": company_types,
            "discriminates": bool(doc_type) and company_types.get(doc_type, False),
            "provinces": PROVINCES, "vat_rates": [f"{r:g}" for r in VAT_RATES],
            "stock_here": services.stock_managed_here(), "rubros": RUBROS, "supplier": supplier,
        }  # fmt: skip

    # --- GET -------------------------------------------------------------
    def get(self, request, pk=None):
        order = None
        if self.purchase is not None:
            form = PurchaseForm(initial=self.initial_from(self.purchase))
            lines = self.lines_from(self.purchase)
            iibb = [
                {"jurisdiction": i.jurisdiction, "amount": _fmt(i.amount)} for i in self.purchase.iibb.all()
            ]
            mode = "lines" if lines else "amounts"
            limited = self.purchase.effects_applied
            if self.purchase.is_voided:
                messages.error(request, "La compra está anulada: no se edita.")
                return redirect("purchasing:purchase_detail", pk=self.purchase.pk)
            return render(
                request, self.template, self.context(form, lines=lines, iibb=iibb, mode=mode, limited=limited)
            )
        source = request.GET.get("copiar", "")
        if pk_int(source) is not None and (src := Purchase.objects.filter(pk=pk_int(source)).first()):
            form = PurchaseForm(initial=self.initial_from(src, duplicate=True))
            lines = self.lines_from(src)
            iibb = [{"jurisdiction": i.jurisdiction, "amount": _fmt(i.amount)} for i in src.iibb.all()]
            for ln in lines:
                ln["order_line_id"] = ""
            mode = "lines" if lines else "amounts"
        else:
            today = timezone.localdate()
            initial = {"issued_on": today, "accounting_date": today, "currency": "ARS", "exchange_rate": "1"}
            lines, iibb, mode = [], [], "amounts"
            sup = request.GET.get("proveedor", "")
            if pk_int(sup) is not None:
                initial["supplier"] = pk_int(sup)
            oc = request.GET.get("oc", "")
            if pk_int(oc) is not None and (order := order_services_get(pk_int(oc))):
                pre = order_services.purchase_prefill(order)
                initial.update(
                    supplier=pre["supplier"],
                    currency=pre["currency"],
                    exchange_rate=_fmt(pre["exchange_rate"]),
                )
                lines = [
                    {
                        **ln, "quantity": _fmt_qty(ln["quantity"]), "unit_cost": _fmt(ln["unit_cost"]),
                        "bonus": _fmt(ln["bonus"]), "d1": "", "d2": "", "d3": "", "vat": _fmt_qty(ln["vat"]).replace(",", "."),
                    }
                    for ln in pre["lines"]
                ]  # fmt: skip
                mode = "lines"
                if not lines:
                    messages.info(request, "La orden ya se recibió completa: no quedan líneas pendientes.")
            form = PurchaseForm(initial=initial)
        return render(
            request, self.template, self.context(form, lines=lines, iibb=iibb, mode=mode, order=order)
        )

    # --- POST ------------------------------------------------------------
    def post(self, request, pk=None):
        post = request.POST
        limited = self.purchase is not None and self.purchase.effects_applied
        form = PurchaseForm(post, request.FILES)
        mode = "lines" if post.get("mode") == "lines" else "amounts"
        lines_raw, iibb_raw = self.lines_from_post(post), self.iibb_from_post(post)
        order = order_services_get(pk_int(post.get("order_id"))) if pk_int(post.get("order_id")) is not None else None
        if limited:
            return self.save_limited(request, form, lines_raw, iibb_raw)
        action = post.get("accion", "guardar")
        errors: list[str] = []
        valid = form.is_valid()
        try:
            lines = parse_lines(post) if mode == "lines" else []
            iibb = parse_iibb(post)
        except PurchaseError as exc:
            errors += exc.errors
            lines, iibb, valid = [], [], False
        if action == "calcular":
            preview = None
            if valid or form.cleaned_data.get("doc_type"):
                fields = {**form.cleaned_data}
                for name, field in form.fields.items():
                    if name == "exchange_rate" or not isinstance(field, DecimalText):
                        continue
                    fields[name] = fields.get(name) or Decimal(0)
                fields["vat_amount"] = None
                fields["discount_mode"] = fields.get("discount_mode") or Purchase.DiscountMode.ACCUMULATE
                preview = services.preview(fields, lines, iibb)
                data = form.data.copy()
                data["vat_amount"] = _fmt(preview["proposed_vat"]) or "0"
                form = PurchaseForm(data, request.FILES)
                form.is_valid()
            return render(
                request, self.template,
                self.context(form, lines=lines_raw, iibb=iibb_raw, mode=mode, preview=preview, errors=errors, order=order),
            )  # fmt: skip
        if not valid:
            return render(
                request, self.template,
                self.context(form, lines=lines_raw, iibb=iibb_raw, mode=mode, errors=errors, order=order), status=400,
            )  # fmt: skip
        fields = form.fields_dict()
        if order is not None:
            fields["order"] = order
        upload = form.cleaned_data.get("attachment")
        try:
            if self.purchase is None:
                purchase, notices = services.create_purchase(
                    supplier=form.cleaned_data["supplier"], fields=fields, lines=lines, iibb=iibb, upload=upload,
                    user=request.user, request=request,
                )  # fmt: skip
                messages.success(request, f"Cargamos {purchase.short_label} {purchase.number}.")
            else:
                purchase, notices = services.update_purchase(
                    self.purchase, supplier=form.cleaned_data["supplier"], fields=fields, lines=lines, iibb=iibb,
                    upload=upload, user=request.user, request=request,
                )  # fmt: skip
                messages.success(request, "Guardamos los cambios.")
        except PurchaseError as exc:
            errors += exc.errors
            return render(
                request, self.template,
                self.context(form, lines=lines_raw, iibb=iibb_raw, mode=mode, errors=errors, order=order), status=400,
            )  # fmt: skip
        except Exception as exc:
            from django.core.exceptions import PermissionDenied

            from apps.inventory.services import StockError

            if isinstance(exc, PermissionDenied):
                raise
            if isinstance(exc, StockError):
                return render(
                    request, self.template,
                    self.context(form, lines=lines_raw, iibb=iibb_raw, mode=mode, errors=[str(exc)], order=order),
                    status=400,
                )  # fmt: skip
            raise
        for notice in notices:
            messages.warning(request, notice)
        return redirect("purchasing:purchase_detail", pk=purchase.pk)

    def save_limited(self, request, form, lines_raw, iibb_raw):
        allowed = ("due_1", "due_2", "rubro", "category", "notes")
        for name in form.fields:
            if name not in (*allowed, "attachment"):
                form.fields[name].disabled = True
                form.fields[name].required = False
        valid = form.is_valid()
        if valid:
            try:
                services.update_limited(
                    self.purchase, fields={k: form.cleaned_data[k] for k in allowed},
                    upload=form.cleaned_data.get("attachment"), user=request.user, request=request,
                )  # fmt: skip
                messages.success(request, "Guardamos los datos complementarios.")
                return redirect("purchasing:purchase_detail", pk=self.purchase.pk)
            except PurchaseError as exc:
                return render(
                    request, self.template,
                    self.context(form, lines=lines_raw, iibb=iibb_raw, mode="lines" if lines_raw else "amounts", errors=exc.errors, limited=True),
                    status=400,
                )  # fmt: skip
        return render(
            request, self.template,
            self.context(form, lines=self.lines_from(self.purchase), iibb=iibb_raw, mode="lines" if lines_raw else "amounts", limited=True),
            status=400,
        )  # fmt: skip


def order_services_get(pk: int):
    from .models import PurchaseOrder

    return PurchaseOrder.objects.select_related("supplier").filter(pk=pk).first()


class PurchaseVoidView(PanelPermissionRequiredMixin, View):
    permission_required = "purchasing.void_purchase"
    template = "purchasing/purchase_void.html"

    def get(self, request, pk):
        purchase = get_object_or_404(Purchase.objects.select_related("supplier"), pk=pk)
        return render(
            request, self.template, {"purchase": purchase, "stock_here": services.stock_managed_here()}
        )

    def post(self, request, pk):
        purchase = get_object_or_404(Purchase.objects.select_related("supplier"), pk=pk)
        action = request.POST.get("accion", "anular")
        try:
            if action == "borrar":
                services.delete_purchase(purchase, user=request.user, request=request)
                messages.success(request, "Borramos la compra.")
                return redirect("purchasing:purchases")
            notices = services.void_purchase(
                purchase, reason=request.POST.get("reason", ""), user=request.user, request=request
            )
        except PurchaseError as exc:
            messages.error(request, " ".join(exc.errors))
            return redirect(f"{reverse('purchasing:purchase_void', args=[pk])}")
        except Exception as exc:
            from apps.inventory.services import StockError

            if isinstance(exc, StockError):
                messages.error(request, str(exc))
                return redirect("purchasing:purchase_void", pk=pk)
            raise
        messages.success(
            request, "Anulamos la compra. El stock y el asiento quedaron con su movimiento inverso."
        )
        for notice in notices:
            messages.warning(request, notice)
        return redirect("purchasing:purchase_detail", pk=pk)


class ProductSearchView(PanelPermissionRequiredMixin, TemplateView):
    """Busca productos para una línea de compra y propone el último costo s/IVA."""

    permission_required = "purchasing.add_purchase"
    template_name = "purchasing/_product_search.html"

    def has_permission(self):
        user = self.request.user
        return user.has_perm("purchasing.add_purchase") or user.has_perm("purchasing.add_purchaseorder")

    def get_context_data(self, **kwargs):
        q = self.request.GET.get("q", "").strip()
        rows = []
        if len(q) >= 2:
            variants = (
                Variant.objects.filter(is_active=True)
                .select_related("product")
                .filter(Q(sku__icontains=q) | Q(product__name__icontains=q) | Q(barcode__icontains=q))[:8]
            )
            for v in variants:
                cost = pricing.current_cost(v)
                attrs = " / ".join(str(x) for x in v.attributes.values())
                desc = f"{v.product.name} ({attrs})" if attrs else v.product.name
                rows.append((v, desc[:300], cost.cost if cost else None))
        return {"rows": rows}


# ── Historial de compras (reporte por variante) ──────────────────────────────


class HistoryView(PanelPermissionRequiredMixin, ListView):
    """Cada línea comprada: fecha, comprobante, proveedor, producto, moneda, costo, IVA, bonificación y cantidad."""

    permission_required = "purchasing.view_purchase"
    template_name = "purchasing/history.html"
    context_object_name = "items"
    paginate_by = 50

    def filters(self):
        g = self.request.GET
        return {k: g.get(k, "").strip() for k in ("q", "proveedor", "desde", "hasta")}

    def get_queryset(self):
        f = self.filters()
        qs = PurchaseLine.objects.filter(purchase__status=Purchase.Status.ACTIVE).select_related(
            "purchase__supplier", "variant__product"
        )
        if f["q"]:
            qs = qs.filter(
                Q(variant__sku__icontains=f["q"])
                | Q(variant__product__name__icontains=f["q"])
                | Q(description__icontains=f["q"])
            )
        if (sid := pk_int(f["proveedor"])) is not None:
            qs = qs.filter(purchase__supplier_id=sid)
        if _date(f["desde"]):
            qs = qs.filter(purchase__accounting_date__gte=_date(f["desde"]))
        if _date(f["hasta"]):
            qs = qs.filter(purchase__accounting_date__lte=_date(f["hasta"]))
        return qs.order_by("-purchase__accounting_date", "-id")

    def render_to_response(self, context, **kwargs):
        if self.request.GET.get("exportar") == "csv":

            def rows():
                yield ["Fecha", "Comprobante", "Proveedor", "Documento", "Código", "Producto", "Moneda",
                       "Costo s/IVA", "IVA %", "Bonificación %", "Cantidad"]  # fmt: skip
                for ln in self.get_queryset():
                    p = ln.purchase
                    yield [
                        p.accounting_date.isoformat(), f"{p.short_label} {p.number}", p.supplier.legal_name,
                        p.supplier.tax_id, ln.variant.sku if ln.variant else "", ln.description, p.currency,
                        _num(ln.unit_cost), f"{ln.vat_rate:g}", f"{ln.bonus_pct:g}", f"{ln.quantity:g}",
                    ]  # fmt: skip

            return _csv_response("historial-de-compras", rows())
        return super().render_to_response(context, **kwargs)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        f = self.filters()
        ctx.update(
            f=f,
            suppliers=Supplier.objects.order_by("legal_name"),
            querystring=urlencode({k: v for k, v in f.items() if v}),
            filtered=any(f.values()),
            stock_here=services.stock_managed_here(),
        )
        return ctx


def stock_notice() -> bool:
    return not sources.is_owned_by_system("stock")
