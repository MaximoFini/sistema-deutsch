"""Pantallas de presupuestos (RC-04): listado con filtros y exportación, alta y edición, ficha con acciones."""

import csv
from datetime import datetime
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views import View
from django.views.generic import DetailView, ListView, TemplateView

from apps.accounts.mixins import PanelPermissionRequiredMixin
from apps.catalog.models import Variant
from apps.core.safe import csv_safe, to_int
from apps.customers.models import Customer, sellers

from . import quotes
from .models import Quote, Shipment
from .pdf import quote_pdf
from .quotes import QuoteError, QuoteLineInput

EXPORT_HEADER = ["Número", "Fecha", "Cliente", "Estado", "Vendedor", "Válido hasta", "Neto", "IVA", "Total"]


def _date(value):
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


def _pk(value) -> int | None:
    """Id de un parámetro de URL o formulario: solo dígitos y que quepa en un entero de la base."""
    number = to_int(value)
    return number if number is not None and number < 2**31 else None


def _dec(value, default=None):
    text = str(value or "").strip()
    if not text:
        return default
    try:
        number = Decimal(text.replace(",", "."))
    except InvalidOperation:
        raise QuoteError(f"«{text}» no es un número.") from None
    if not number.is_finite():
        raise QuoteError(f"«{text}» no es un número.")
    return number


class QuoteListView(PanelPermissionRequiredMixin, ListView):
    permission_required = "sales.view_quote"
    template_name = "sales/quote_list.html"
    context_object_name = "items"
    paginate_by = 50

    def filters(self):
        g = self.request.GET
        return {k: g.get(k, "").strip() for k in ("q", "estado", "vendedor", "desde", "hasta", "validez")}

    def get_queryset(self):
        f = self.filters()
        qs = Quote.objects.select_related("customer", "seller")
        if f["q"]:
            q = f["q"]
            cond = Q(customer__legal_name__icontains=q) | Q(title__icontains=q)
            if (number := _pk(q)) is not None:
                cond |= Q(number=number)
            qs = qs.filter(cond)
        today = timezone.localdate()
        open_states = (Quote.Status.DRAFT, Quote.Status.SENT, Quote.Status.APPROVED)
        if f["estado"] == "expired":
            qs = qs.filter(status__in=open_states, valid_until__lt=today)
        elif f["estado"] in Quote.Status.values:
            qs = qs.filter(status=f["estado"])
        if f["vendedor"]:
            seller_id = _pk(f["vendedor"])
            qs = qs.filter(seller_id=seller_id) if seller_id is not None else qs.none()
        if _date(f["desde"]):
            qs = qs.filter(issued_on__gte=_date(f["desde"]))
        if _date(f["hasta"]):
            qs = qs.filter(issued_on__lte=_date(f["hasta"]))
        if f["validez"] == "vigentes":
            qs = qs.filter(valid_until__gte=today)
        return qs

    def render_to_response(self, context, **kwargs):
        if self.request.GET.get("exportar") == "csv":
            return self.export()
        return super().render_to_response(context, **kwargs)

    def export(self):
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = 'attachment; filename="presupuestos.csv"'
        response.write("﻿")
        writer = csv.writer(response, delimiter=";")
        writer.writerow(EXPORT_HEADER)
        for q in self.get_queryset():
            writer.writerow(
                [
                    f"{q.number:08d}",
                    q.issued_on.isoformat(),
                    csv_safe(q.customer.legal_name),
                    q.display_status,
                    csv_safe(str(q.seller or "")),
                    q.valid_until.isoformat(),
                    str(q.taxed_net + q.untaxed_net),
                    str(q.vat_total),
                    str(q.total),
                ]
            )
        return response

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        f = self.filters()
        ctx.update(
            f=f,
            sellers=sellers(),
            status_choices=[*Quote.Status.choices, ("expired", "Vencido")],
            querystring="&".join(f"{k}={v}" for k, v in f.items() if v),
        )
        return ctx


class QuoteDetailView(PanelPermissionRequiredMixin, DetailView):
    permission_required = "sales.view_quote"
    model = Quote
    template_name = "sales/quote_detail.html"
    context_object_name = "quote"

    def get_queryset(self):
        return Quote.objects.select_related("customer", "seller", "converted_order")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        quote = self.object
        ctx.update(
            lines=quote.lines.select_related("variant"),
            expired=quote.is_expired(),
            editable=quotes.is_editable(quote),
            delivery_methods=[(c, label) for c, label in Shipment.Method.choices],
            transitions=[(to, Quote.Status(to).label) for to in quotes.TRANSITIONS.get(quote.status, ())],
            delivery_notes=quote.delivery_notes.all(),
        )
        return ctx


class QuoteFormView(PanelPermissionRequiredMixin, View):
    """Alta y edición. Las líneas se mandan como listas paralelas (producto, descripción, cantidad, precio…)."""

    permission_required = "sales.add_quote"
    template = "sales/quote_form.html"

    def dispatch(self, request, *args, **kwargs):
        self.quote = None
        if "pk" in kwargs:
            self.quote = get_object_or_404(Quote.objects.select_related("customer"), pk=kwargs["pk"])
        return super().dispatch(request, *args, **kwargs)

    def has_permission(self):
        if self.quote is not None:
            return self.request.user.has_perm("sales.change_quote")
        return super().has_permission()

    def context(self, **extra):
        quote = self.quote
        initial_lines = []
        form = extra.get("form")
        if form is not None:
            keys = ("variant_id", "description", "quantity", "price", "discount", "vat")
            for row in zip(*(form.getlist(k) for k in keys), strict=False):
                if any(row[:2]) or row[3]:
                    initial_lines.append(dict(zip(keys, row, strict=True)))
        elif quote is not None:
            for line in quote.lines.select_related("variant"):
                initial_lines.append(
                    {
                        "variant_id": line.variant_id or "",
                        "description": line.description,
                        "quantity": f"{line.quantity:g}",
                        "price": f"{line.unit_price}",
                        "discount": f"{line.discount_pct:g}",
                        "vat": f"{line.vat_rate:g}",
                    }
                )
        return {
            "quote": quote,
            "sellers": sellers(),
            "vat_rates": [f"{r:g}" for r in quotes.VAT_RATES],
            "today": timezone.localdate(),
            "default_valid_until": quotes.default_valid_until(),
            "initial_lines": initial_lines,
            **extra,
        }

    def get(self, request, pk=None):
        if self.quote is not None and not quotes.is_editable(self.quote):
            messages.error(request, "Solo se puede editar un presupuesto en borrador.")
            return redirect("quotes:detail", pk=self.quote.pk)
        return render(request, self.template, self.context())

    def parse(self, p):
        customer = Customer.objects.filter(pk=_pk(p.get("customer_id")) or 0).first()
        lines = []
        rows = zip(
            p.getlist("variant_id"),
            p.getlist("description"),
            p.getlist("quantity"),
            p.getlist("price"),
            p.getlist("discount"),
            p.getlist("vat"),
            strict=False,
        )
        for vid, desc, qty, price, disc, vat in rows:
            if not (vid or desc.strip() or str(price).strip()):
                continue
            variant = Variant.objects.select_related("product").filter(pk=_pk(vid) or 0).first() if vid else None
            if vid and variant is None:
                raise QuoteError("Uno de los productos ya no está en el catálogo. Sacalo y buscalo de nuevo.")
            lines.append(
                QuoteLineInput(
                    variant=variant,
                    description=desc.strip(),
                    quantity=_dec(qty, Decimal(0)),
                    unit_price=_dec(price, Decimal(0)),
                    discount_pct=_dec(disc, Decimal(0)),
                    vat_rate=_dec(vat, Decimal(21)),
                )
            )
        seller = None
        if (seller_id := _pk(p.get("seller"))) is not None:
            seller = sellers().filter(pk=seller_id).first()
        issued_on = _date(p.get("issued_on")) or timezone.localdate()
        valid_until = _date(p.get("valid_until")) or quotes.default_valid_until(issued_on)
        return {
            "customer": customer,
            "lines": lines,
            "issued_on": issued_on,
            "valid_until": valid_until,
            "payment_terms": p.get("payment_terms", ""),
            "seller": seller,
            "notes": p.get("notes", ""),
            "title": p.get("title", ""),
        }

    def post(self, request, pk=None):
        try:
            data = self.parse(request.POST)
            if self.quote is None:
                quote = quotes.create_quote(user=request.user, request=request, **data)
                messages.success(request, f"Presupuesto {quote.number:08d} guardado.")
            else:
                quote = quotes.update_quote(self.quote, user=request.user, request=request, **data)
                messages.success(request, "Cambios guardados.")
        except QuoteError as exc:
            messages.error(request, str(exc))
            return render(request, self.template, self.context(form=request.POST), status=400)
        return redirect("quotes:detail", pk=quote.pk)


class QuoteActionView(PanelPermissionRequiredMixin, View):
    """Acciones de la ficha: cambiar estado, convertir, duplicar, enviar por email."""

    permission_required = "sales.view_quote"
    http_method_names = ["post"]

    def post(self, request, pk, action):
        quote = get_object_or_404(Quote, pk=pk)
        try:
            if action == "estado":
                quotes.set_status(quote, request.POST.get("to", ""), user=request.user, request=request)
                messages.success(request, "Estado actualizado.")
            elif action == "convertir":
                order = quotes.convert_to_order(
                    quote,
                    user=request.user,
                    delivery=request.POST.get("delivery") or Shipment.Method.PICKUP,
                    request=request,
                )
                messages.success(request, f"Se creó el pedido {order.channel_reference}.")
                return redirect("sales:detail", pk=order.pk)
            elif action == "duplicar":
                new = quotes.duplicate(quote, user=request.user, request=request)
                messages.success(request, f"Duplicado como presupuesto {new.number:08d} (borrador).")
                return redirect("quotes:detail", pk=new.pk)
            elif action == "enviar":
                quotes.send_by_email(quote, user=request.user, request=request)
                messages.success(
                    request, f"El email con el PDF quedó en la cola para {quote.customer.email}."
                )
            else:
                raise Http404
        except QuoteError as exc:
            messages.error(request, str(exc))
        except PermissionDenied:
            messages.error(request, "No tenés permiso para hacer esto.")
        return redirect("quotes:detail", pk=quote.pk)


class QuotePdfView(PanelPermissionRequiredMixin, View):
    permission_required = "sales.view_quote"

    def get(self, request, pk):
        quote = get_object_or_404(Quote, pk=pk)
        response = HttpResponse(quote_pdf(quote), content_type="application/pdf")
        response["Content-Disposition"] = f'inline; filename="presupuesto-{quote.number:08d}.pdf"'
        return response


class QuoteCustomerSearchView(PanelPermissionRequiredMixin, TemplateView):
    permission_required = "sales.add_quote"
    template_name = "sales/_customer_search.html"

    def get_context_data(self, **kwargs):
        q = self.request.GET.get("q", "").strip()
        results = []
        if len(q) >= 2:
            results = Customer.objects.filter(
                Q(legal_name__icontains=q) | Q(trade_name__icontains=q) | Q(tax_id__icontains=q)
            ).order_by("legal_name")[:8]
        return {"results": results}


class QuoteProductSearchView(PanelPermissionRequiredMixin, TemplateView):
    """Busca productos y propone el precio sin IVA (con el descuento fijo del cliente elegido)."""

    permission_required = "sales.add_quote"
    template_name = "sales/_quote_product_search.html"

    def get_context_data(self, **kwargs):
        q = self.request.GET.get("q", "").strip()
        customer = Customer.objects.filter(pk=_pk(self.request.GET.get("customer_id")) or 0).first()
        rows = []
        if len(q) >= 2:
            variants = (
                Variant.objects.filter(is_active=True)
                .select_related("product")
                .filter(
                    Q(sku__icontains=q)
                    | Q(product__name__icontains=q)
                    | Q(barcode__icontains=q)
                    | Q(label_code__code__iexact=q)
                )[:8]
            )
            rows = [
                (v, quotes.variant_description(v), quotes.suggested_net_price(v, customer)) for v in variants
            ]
        return {"rows": rows}
