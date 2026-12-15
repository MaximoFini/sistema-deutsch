"""Pantallas de remitos (RC-04): listado, emisión desde un pedido o un presupuesto, ficha, PDF y anulación."""

import csv
from datetime import datetime
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views import View
from django.views.generic import DetailView, ListView

from apps.accounts.mixins import PanelPermissionRequiredMixin
from apps.core.safe import csv_safe, to_int

from . import delivery
from .delivery import DeliveryNoteError, NoteLineInput
from .models import DeliveryNote, Quote, SalesDocument, SalesLine
from .pdf import delivery_note_pdf

EXPORT_HEADER = ["Número", "Fecha", "Cliente", "Domicilio", "Transporte", "Bultos", "Pedido", "Estado"]


def _date(value):
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


def _pk(value) -> int | None:
    """Id de un parámetro de URL o formulario: solo dígitos y que quepa en un entero de la base."""
    number = to_int(value)
    return number if number is not None and number < 2**31 else None


def _qty(value) -> Decimal:
    try:
        number = Decimal(str(value).strip().replace(",", ".") or 0)
    except InvalidOperation:
        raise DeliveryNoteError(f"«{value}» no es una cantidad válida.") from None
    if not number.is_finite():
        raise DeliveryNoteError(f"«{value}» no es una cantidad válida.")
    return number


class DeliveryNoteListView(PanelPermissionRequiredMixin, ListView):
    permission_required = "sales.view_deliverynote"
    template_name = "sales/delivery_list.html"
    context_object_name = "items"
    paginate_by = 50

    def filters(self):
        g = self.request.GET
        return {k: g.get(k, "").strip() for k in ("q", "desde", "hasta", "anulados")}

    def get_queryset(self):
        f = self.filters()
        qs = DeliveryNote.objects.select_related("customer", "order")
        if f["q"]:
            cond = Q(customer__legal_name__icontains=f["q"]) | Q(address__icontains=f["q"])
            if (number := _pk(f["q"])) is not None:
                cond |= Q(number=number)
            qs = qs.filter(cond)
        if _date(f["desde"]):
            qs = qs.filter(issued_on__gte=_date(f["desde"]))
        if _date(f["hasta"]):
            qs = qs.filter(issued_on__lte=_date(f["hasta"]))
        if f["anulados"] != "1":
            qs = qs.filter(voided_at__isnull=True)
        return qs

    def render_to_response(self, context, **kwargs):
        if self.request.GET.get("exportar") == "csv":
            response = HttpResponse(content_type="text/csv; charset=utf-8")
            response["Content-Disposition"] = 'attachment; filename="remitos.csv"'
            response.write("﻿")
            writer = csv.writer(response, delimiter=";")
            writer.writerow(EXPORT_HEADER)
            for n in self.get_queryset():
                writer.writerow(
                    [
                        n.full_number,
                        n.issued_on.isoformat(),
                        csv_safe(n.customer.legal_name),
                        csv_safe(n.address),
                        csv_safe(n.transport),
                        n.packages,
                        csv_safe(n.order.channel_reference) if n.order_id else "",
                        "Anulado" if n.voided_at else "Vigente",
                    ]
                )
            return response
        return super().render_to_response(context, **kwargs)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        f = self.filters()
        ctx.update(f=f, querystring="&".join(f"{k}={v}" for k, v in f.items() if v))
        return ctx


class DeliveryNoteDetailView(PanelPermissionRequiredMixin, DetailView):
    permission_required = "sales.view_deliverynote"
    model = DeliveryNote
    template_name = "sales/delivery_detail.html"
    context_object_name = "note"

    def get_queryset(self):
        return DeliveryNote.objects.select_related("customer", "order", "quote")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["lines"] = self.object.lines.all()
        return ctx


class DeliveryNoteCreateView(PanelPermissionRequiredMixin, View):
    """Emisión: el encabezado y las cantidades se proponen desde el pedido o el presupuesto y se pueden ajustar."""

    permission_required = "sales.add_deliverynote"
    template = "sales/delivery_form.html"

    def source(self, request):
        data = request.POST if request.method == "POST" else request.GET
        order = quote = None
        order_id, quote_id = _pk(data.get("pedido")), _pk(data.get("presupuesto"))
        if order_id is not None:
            order = get_object_or_404(
                SalesDocument.objects.select_related("customer"), pk=order_id, doc_type="order"
            )
        elif quote_id is not None:
            quote = get_object_or_404(Quote.objects.select_related("customer"), pk=quote_id)
        return order, quote

    def build_rows(self, order, quote):
        """Filas del formulario: (id de la línea de origen, descripción, cantidad propuesta, tope)."""
        if order is not None:
            return [
                {
                    "key": f"o{line.pk}",
                    "description": line.description_snapshot,
                    "qty": pending,
                    "max": pending,
                }
                for line, pending in delivery.pending_lines(order)
            ]
        if quote is not None:
            return [
                {"key": f"q{line.pk}", "description": line.description, "qty": line.quantity, "max": None}
                for line in quote.lines.all()
            ]
        return []

    def context(self, order, quote, **extra):
        customer = order.customer if order else (quote.customer if quote else None)
        return {
            "order": order,
            "quote": quote,
            "customer": customer,
            "rows": self.build_rows(order, quote),
            "address": delivery.suggested_address(customer, order),
            "today": timezone.localdate(),
            "point_of_sale": delivery.DEFAULT_POINT_OF_SALE,
            **extra,
        }

    def get(self, request):
        order, quote = self.source(request)
        if order is None and quote is None:
            messages.info(request, "Los remitos se emiten desde un pedido o desde un presupuesto.")
            return redirect("remitos:list")
        if order is not None and (order.is_historical or order.status == "cancelled"):
            messages.error(
                request, "No se emiten remitos de un pedido cancelado ni de un pedido histórico importado."
            )
            return redirect("sales:detail", pk=order.pk)
        ctx = self.context(order, quote)
        if order is not None and not ctx["rows"]:
            messages.info(request, "Este pedido ya se remitió completo.")
            return redirect("sales:detail", pk=order.pk)
        return render(request, self.template, ctx)

    def post(self, request):
        order, quote = self.source(request)
        if order is None and quote is None:
            return redirect("remitos:list")
        p = request.POST
        try:
            lines = []
            order_lines = (
                {f"o{line.pk}": line for line in SalesLine.objects.filter(document=order)} if order else {}
            )
            quote_lines = (
                {f"q{line.pk}": line for line in quote.lines.select_related("variant")} if quote else {}
            )
            for key in p.getlist("line"):
                qty = _qty(p.get(f"qty_{key}", "0"))
                if qty <= 0:
                    continue
                if key in order_lines:
                    ol = order_lines[key]
                    lines.append(
                        NoteLineInput(
                            quantity=qty,
                            description=ol.description_snapshot,
                            order_line=ol,
                            variant=ol.variant,
                        )
                    )
                elif key in quote_lines:
                    ql = quote_lines[key]
                    lines.append(NoteLineInput(quantity=qty, description=ql.description, variant=ql.variant))
            customer = order.customer if order else quote.customer
            point_of_sale = delivery.DEFAULT_POINT_OF_SALE
            if (p.get("point_of_sale") or "").strip():
                point_of_sale = to_int(p["point_of_sale"])
                if point_of_sale is None:
                    raise ValueError("punto de venta")
            note = delivery.create_delivery_note(
                customer=customer,
                address=p.get("address", ""),
                lines=lines,
                user=request.user,
                point_of_sale=point_of_sale,
                issued_on=_date(p.get("issued_on")),
                sales_condition=p.get("sales_condition", ""),
                transport=p.get("transport", ""),
                packages=p.get("packages") or 1,
                notes=p.get("notes", ""),
                order=order,
                quote=quote,
                request=request,
            )
        except (DeliveryNoteError, ValueError) as exc:
            messages.error(
                request,
                str(exc)
                if isinstance(exc, DeliveryNoteError)
                else "Revisá el punto de venta y los bultos: tienen que ser números enteros.",
            )
            return render(request, self.template, self.context(order, quote, form=p), status=400)
        messages.success(request, f"Remito {note.full_number} emitido.")
        return redirect("remitos:detail", pk=note.pk)


class DeliveryNoteEditView(PanelPermissionRequiredMixin, View):
    permission_required = "sales.change_deliverynote"
    http_method_names = ["post"]

    def post(self, request, pk):
        note = get_object_or_404(DeliveryNote, pk=pk)
        p = request.POST
        try:
            delivery.update_header(
                note,
                user=request.user,
                address=p.get("address", ""),
                sales_condition=p.get("sales_condition", ""),
                transport=p.get("transport", ""),
                packages=p.get("packages") or 1,
                notes=p.get("notes", ""),
                request=request,
            )
            messages.success(request, "Cambios guardados.")
        except DeliveryNoteError as exc:
            messages.error(request, str(exc))
        except ValueError:
            messages.error(request, "Los bultos tienen que ser un número entero.")
        return redirect("remitos:detail", pk=note.pk)


class DeliveryNoteVoidView(PanelPermissionRequiredMixin, View):
    permission_required = "sales.void_deliverynote"
    http_method_names = ["post"]

    def post(self, request, pk):
        note = get_object_or_404(DeliveryNote, pk=pk)
        try:
            delivery.void(note, user=request.user, request=request)
            messages.success(request, f"Remito {note.full_number} anulado. El número no se reutiliza.")
        except DeliveryNoteError as exc:
            messages.error(request, str(exc))
        return redirect("remitos:detail", pk=note.pk)


class DeliveryNotePdfView(PanelPermissionRequiredMixin, View):
    permission_required = "sales.view_deliverynote"

    def get(self, request, pk):
        note = get_object_or_404(DeliveryNote, pk=pk)
        response = HttpResponse(delivery_note_pdf(note), content_type="application/pdf")
        response["Content-Disposition"] = (
            f'inline; filename="remito-{note.point_of_sale:04d}-{note.number:08d}.pdf"'
        )
        return response
