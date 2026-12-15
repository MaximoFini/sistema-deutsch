"""Pantallas de órdenes de compra (RC-09, T4)."""

import csv
from decimal import Decimal

from django import forms
from django.contrib import messages
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import urlencode
from django.views import View
from django.views.generic import ListView, TemplateView

from apps.accounts.mixins import PanelPermissionRequiredMixin
from apps.catalog.models import Variant

from . import orders
from .constants import VAT_RATES
from .models import PurchaseOrder, Supplier
from .numbers import csv_cell, pk_int
from .numbers import parse_ar as parse_decimal
from .orders import OrderError
from .views import _date, _dec, _fmt, _fmt_qty

KEYS = ("variant_id", "description", "quantity", "unit_cost", "bonus", "vat")


def parse_order_lines(post) -> list[dict]:
    out = []
    for n, row in enumerate(zip(*(post.getlist(k) for k in KEYS), strict=False), start=1):
        vid, desc, qty, cost, bonus, vat = row
        if not (vid or desc.strip() or str(cost).strip()):
            continue
        variant = Variant.objects.filter(pk=pk_int(vid)).first() if pk_int(vid) is not None else None
        if vid and variant is None:
            raise OrderError(f"Línea {n}: el producto ya no está en el catálogo.")
        try:
            out.append(
                {
                    "variant": variant, "description": desc.strip(),
                    "quantity": _dec(qty, f"Línea {n}: la cantidad", Decimal(0)),
                    "unit_cost": _dec(cost, f"Línea {n}: el costo", Decimal(0)),
                    "bonus_pct": _dec(bonus, f"Línea {n}: la bonificación", Decimal(0)),
                    "vat_rate": _dec(vat, f"Línea {n}: el IVA", Decimal(21)),
                }
            )  # fmt: skip
        except Exception as exc:
            raise OrderError(getattr(exc, "errors", [str(exc)])) from None
    return out


class OrderListView(PanelPermissionRequiredMixin, ListView):
    permission_required = "purchasing.view_purchaseorder"
    template_name = "purchasing/order_list.html"
    context_object_name = "items"
    paginate_by = 50

    def filters(self):
        g = self.request.GET
        return {k: g.get(k, "").strip() for k in ("q", "proveedor", "estado", "desde", "hasta")}

    def get_queryset(self):
        f = self.filters()
        qs = PurchaseOrder.objects.select_related("supplier")
        if f["q"]:
            cond = Q(supplier__legal_name__icontains=f["q"]) | Q(area__icontains=f["q"])
            if pk_int(f["q"]) is not None:
                cond |= Q(number=pk_int(f["q"]))
            qs = qs.filter(cond)
        if (sid := pk_int(f["proveedor"])) is not None:
            qs = qs.filter(supplier_id=sid)
        if _date(f["desde"]):
            qs = qs.filter(date__gte=_date(f["desde"]))
        if _date(f["hasta"]):
            qs = qs.filter(date__lte=_date(f["hasta"]))
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        f = self.filters()
        rows = []
        for o in ctx["items"]:
            state = orders.status_of(o)
            if f["estado"] and f["estado"] != state:
                continue
            rows.append((o, state, orders.totals(o)["total"]))
        ctx.update(
            rows=rows, f=f, suppliers=Supplier.objects.order_by("legal_name"),
            status_choices=list(orders.STATUS_LABELS.items()), labels=orders.STATUS_LABELS, tones=orders.STATUS_TONES,
            querystring=urlencode({k: v for k, v in f.items() if v}), filtered=any(f.values()),
            can_add=self.request.user.has_perm("purchasing.add_purchaseorder"),
        )  # fmt: skip
        return ctx


class OrderDetailView(PanelPermissionRequiredMixin, TemplateView):
    permission_required = "purchasing.view_purchaseorder"
    template_name = "purchasing/order_detail.html"

    def get_context_data(self, **kwargs):
        order = get_object_or_404(PurchaseOrder.objects.select_related("supplier"), pk=self.kwargs["pk"])
        rows = orders.line_rows(order)
        state = orders.status_of(order, rows)
        user = self.request.user
        has_purchases = order.purchases.exists()
        return super().get_context_data(
            order=order, rows=rows, state=state, label=orders.STATUS_LABELS[state], tone=orders.STATUS_TONES[state],
            totals=orders.totals(order), purchases=order.purchases.select_related("supplier"),
            can_edit=user.has_perm("purchasing.change_purchaseorder") and not order.cancelled_at and not has_purchases,
            can_cancel=user.has_perm("purchasing.change_purchaseorder") and state in (orders.PENDING, orders.PARTIAL),
            can_receive=user.has_perm("purchasing.add_purchase") and state in (orders.PENDING, orders.PARTIAL),
            **kwargs,
        )  # fmt: skip


class OrderFormView(PanelPermissionRequiredMixin, View):
    permission_required = "purchasing.add_purchaseorder"
    template = "purchasing/order_form.html"

    def dispatch(self, request, *args, **kwargs):
        self.order = get_object_or_404(PurchaseOrder, pk=kwargs["pk"]) if "pk" in kwargs else None
        return super().dispatch(request, *args, **kwargs)

    def has_permission(self):
        if self.order is not None:
            return self.request.user.has_perm("purchasing.change_purchaseorder")
        return super().has_permission()

    def context(self, *, data=None, lines=None, errors=()):
        o = self.order
        if data is None:
            today = timezone.localdate()
            data = {
                "supplier": o.supplier_id if o else (self.request.GET.get("proveedor") or ""),
                "area": o.area if o else "", "requester": o.requester if o else "",
                "date": (o.date if o else today).isoformat(),
                "delivery_date": o.delivery_date.isoformat() if o and o.delivery_date else "",
                "currency": o.currency if o else "ARS", "exchange_rate": _fmt(o.exchange_rate) if o else "1",
                "notes": o.notes if o else "",
            }  # fmt: skip
        if lines is None:
            lines = (
                [
                    {
                        "variant_id": ln.variant_id or "", "description": ln.description,
                        "quantity": _fmt_qty(ln.quantity), "unit_cost": _fmt(ln.unit_cost),
                        "bonus": _fmt(ln.bonus_pct), "vat": f"{ln.vat_rate:g}",
                    }
                    for ln in o.lines.all()
                ]
                if o
                else []
            )  # fmt: skip
        return {
            "order": o, "data": data, "lines": lines, "errors": list(errors),
            "suppliers": Supplier.objects.filter(is_active=True).order_by("legal_name"),
            "vat_rates": [f"{r:g}" for r in VAT_RATES],
        }  # fmt: skip

    def get(self, request, pk=None):
        if self.order is not None and (self.order.cancelled_at or self.order.purchases.exists()):
            messages.error(request, "Esta orden ya no se edita (está cancelada o tiene compras).")
            return redirect("purchasing:order_detail", pk=self.order.pk)
        return render(request, self.template, self.context())

    def post(self, request, pk=None):
        p = request.POST
        lines_raw = [
            dict(zip(KEYS, row, strict=True))
            for row in zip(*(p.getlist(k) for k in KEYS), strict=False)
            if any(row[:2]) or row[3]
        ]
        data = {
            k: p.get(k, "")
            for k in (
                "supplier",
                "area",
                "requester",
                "date",
                "delivery_date",
                "currency",
                "exchange_rate",
                "notes",
            )
        }
        errors = []
        try:
            supplier = (
                Supplier.objects.filter(pk=pk_int(data["supplier"])).first()
                if pk_int(data["supplier"]) is not None
                else None
            )
            lines = parse_order_lines(p)
            try:
                rate = parse_decimal(data["exchange_rate"] or "0", "El tipo de cambio")
            except forms.ValidationError as exc:
                raise OrderError(exc.messages[0]) from None
            fields = {
                "area": data["area"], "requester": data["requester"], "date": _date(data["date"]),
                "delivery_date": _date(data["delivery_date"]), "currency": data["currency"] if data["currency"] in ("ARS", "USD") else "ARS",
                "exchange_rate": rate, "notes": data["notes"],
            }  # fmt: skip
            if self.order is None:
                order = orders.create_order(
                    supplier=supplier, fields=fields, lines=lines, user=request.user, request=request
                )
                messages.success(request, f"Creamos la orden de compra {order.number:06d}.")
            else:
                order = orders.update_order(
                    self.order,
                    supplier=supplier,
                    fields=fields,
                    lines=lines,
                    user=request.user,
                    request=request,
                )
                messages.success(request, "Guardamos los cambios.")
        except OrderError as exc:
            errors = exc.errors
            return render(
                request, self.template, self.context(data=data, lines=lines_raw, errors=errors), status=400
            )
        return redirect("purchasing:order_detail", pk=order.pk)


class OrderCancelView(PanelPermissionRequiredMixin, View):
    permission_required = "purchasing.change_purchaseorder"
    http_method_names = ["post"]

    def post(self, request, pk):
        order = get_object_or_404(PurchaseOrder, pk=pk)
        try:
            orders.cancel_order(order, user=request.user, request=request)
            messages.success(request, "Cancelamos la orden de compra.")
        except OrderError as exc:
            messages.error(request, " ".join(exc.errors))
        return redirect("purchasing:order_detail", pk=pk)


class OrderPdfView(PanelPermissionRequiredMixin, View):
    permission_required = "purchasing.view_purchaseorder"

    def get(self, request, pk):
        order = get_object_or_404(PurchaseOrder.objects.select_related("supplier"), pk=pk)
        response = HttpResponse(orders.order_pdf(order), content_type="application/pdf")
        response["Content-Disposition"] = f'inline; filename="orden-de-compra-{order.number:06d}.pdf"'
        return response


class OrderExportView(PanelPermissionRequiredMixin, View):
    permission_required = "purchasing.view_purchaseorder"

    def get(self, request, pk):
        order = get_object_or_404(PurchaseOrder.objects.select_related("supplier"), pk=pk)
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="orden-de-compra-{order.number:06d}.csv"'
        response.write("﻿")
        writer = csv.writer(response, delimiter=";")
        for row in orders.detail_rows(order):
            writer.writerow([csv_cell(v) for v in row])
        return response
