"""Pantallas de inventario (RC-13): depósitos, ajustes y transferencias."""

from decimal import Decimal

from django.contrib import messages
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse, reverse_lazy
from django.views import View
from django.views.generic import FormView, ListView

from apps.accounts.mixins import PanelPermissionRequiredMixin
from apps.core import sources

from . import documents, pdf
from .documents import Line, StockError
from .forms import AdjustForm, TransferForm, WarehouseForm
from .models import StockAdjustment, StockTransfer, Warehouse


def _stock_notice():
    return not sources.is_owned_by_system("stock")


class WarehouseListView(PanelPermissionRequiredMixin, ListView):
    permission_required = "inventory.manage_warehouses"
    template_name = "inventory/warehouse_list.html"
    context_object_name = "warehouses"
    queryset = Warehouse.objects.order_by("-is_active", "name")


class WarehouseFormView(PanelPermissionRequiredMixin, FormView):
    permission_required = "inventory.manage_warehouses"
    template_name = "inventory/warehouse_form.html"
    form_class = WarehouseForm
    success_url = reverse_lazy("inventory:warehouses")

    def get_object(self):
        pk = self.kwargs.get("pk")
        return get_object_or_404(Warehouse, pk=pk) if pk else None

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["instance"] = self.get_object()
        return kwargs

    def get_context_data(self, **kwargs):
        return super().get_context_data(object=self.get_object(), **kwargs)

    def form_valid(self, form):
        from apps.audit import services as audit

        existed = form.instance.pk is not None
        with transaction.atomic():
            warehouse = form.save()
            if warehouse.is_default:  # un solo depósito de reservas, cambiado todo junto o nada
                Warehouse.objects.exclude(pk=warehouse.pk).filter(is_default=True).update(is_default=False)
        audit.record(
            self.request.user, "warehouse.updated", warehouse, request=self.request,
            after={"creado": not existed, "nombre": warehouse.name, "por_defecto": warehouse.is_default},
        )  # fmt: skip
        messages.success(self.request, f"Guardamos el depósito {warehouse.name}.")
        return super().form_valid(form)


class WarehouseToggleView(PanelPermissionRequiredMixin, View):
    permission_required = "inventory.manage_warehouses"
    http_method_names = ["post"]

    def post(self, request, pk):
        warehouse = get_object_or_404(Warehouse, pk=pk)
        try:
            documents.set_warehouse_active(
                warehouse, not warehouse.is_active, user=request.user, request=request
            )
            messages.success(request, f"{warehouse.name}: {'activo' if warehouse.is_active else 'inactivo'}.")
        except StockError as exc:
            messages.error(request, str(exc))
        return redirect("inventory:warehouses")


class _DocumentView(PanelPermissionRequiredMixin, FormView):
    """Formulario con vista previa: «Vista previa» valida y muestra cada fila; «Aplicar» graba todo o nada."""

    kind = ""

    def get_context_data(self, **kwargs):
        return super().get_context_data(stock_notice=_stock_notice(), recent=self.recent(), **kwargs)

    def form_valid(self, form):
        content = form.content()
        try:
            rows = documents.parse_csv(content, kind=self.parse_kind(form))
        except StockError as exc:
            form.add_error(None, str(exc))
            return self.form_invalid(form)
        if "apply" not in self.request.POST:
            return self.render_to_response(self.get_context_data(form=form, rows=rows, content=content))
        try:
            doc = self.apply(form, rows)
        except StockError as exc:
            form.add_error(None, str(exc))
            return self.render_to_response(self.get_context_data(form=form, rows=rows, content=content))
        messages.success(self.request, f"Listo: {doc} aplicado ({len(rows)} productos).")
        return redirect(self.get_success_url_for(doc))

    def parse_kind(self, form):
        return self.kind

    def _lines(self, rows):
        bad = [r for r in rows if r.error]
        if bad:
            raise StockError(
                f"Fila {bad[0].number} ({bad[0].sku}): {bad[0].error} No se aplicó ninguna fila."
            )
        return [Line(r.variant, Decimal(r.quantity.replace(",", "."))) for r in rows]


class AdjustView(_DocumentView):
    permission_required = "inventory.adjust_stock"
    template_name = "inventory/adjust.html"
    form_class = AdjustForm
    kind = "adjust"

    def parse_kind(self, form):
        # «Modificar» admite cantidades negativas (restar); «Reemplazar» es el stock nuevo y no puede ser negativo
        return "modify" if form.cleaned_data["mode"] == StockAdjustment.Mode.MODIFY else "adjust"

    def recent(self):
        return StockAdjustment.objects.select_related("warehouse", "created_by")[:10]

    def apply(self, form, rows):
        d = form.cleaned_data
        return documents.adjust(
            warehouse=d["warehouse"], mode=d["mode"], lines=self._lines(rows), user=self.request.user,
            reference=d["reference"], notes=d["notes"], request=self.request,
        )  # fmt: skip

    def get_success_url_for(self, doc):
        return reverse("inventory:adjust")


class TransferView(_DocumentView):
    permission_required = "inventory.transfer_stock"
    template_name = "inventory/transfer.html"
    form_class = TransferForm
    kind = "transfer"

    def recent(self):
        return StockTransfer.objects.select_related("origin", "destination", "created_by")[:10]

    def apply(self, form, rows):
        d = form.cleaned_data
        return documents.transfer(
            origin=d["origin"], destination=d["destination"], lines=self._lines(rows), user=self.request.user,
            reference=d["reference"], notes=d["notes"], request=self.request,
        )  # fmt: skip

    def get_success_url_for(self, doc):
        return reverse("inventory:transfer_pdf", args=[doc.pk])


class TransferPdfView(PanelPermissionRequiredMixin, View):
    permission_required = "inventory.transfer_stock"

    def get(self, request, pk):
        transfer = get_object_or_404(StockTransfer.objects.select_related("origin", "destination"), pk=pk)
        response = HttpResponse(pdf.transfer_pdf(transfer), content_type="application/pdf")
        response["Content-Disposition"] = f'inline; filename="transferencia-{transfer.pk}.pdf"'
        return response
