"""Pantallas de etiquetas QR: lista y avance, impresión, ajustes y escaneo."""

from __future__ import annotations

import json

from django.contrib import messages
from django.core.paginator import Paginator
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views import View
from django.views.generic import TemplateView

from apps.accounts.mixins import PanelPermissionRequiredMixin
from apps.audit import services as audit
from apps.catalog.models import Product

from . import codes, services
from .models import LabelSize, PlacementRule, VariantCode

OPERATE = "labeling.operate_labels"
MANAGE = "labeling.manage_codes"
PAGE_SIZE = 50


def _is_id(raw) -> bool:
    """Solo dígitos ASCII: `"²".isdigit()` es verdadero pero `int("²")` falla."""
    return isinstance(raw, str) and raw.isascii() and raw.isdigit()


def _size_from(request) -> LabelSize | None:
    raw = request.POST.get("size") or request.GET.get("size") or ""
    size = LabelSize.objects.filter(pk=int(raw)).first() if _is_id(raw) else None
    return size or LabelSize.objects.filter(is_default=True).first() or LabelSize.objects.first()


NO_SIZE = "No hay ningún tamaño de etiqueta cargado. Agregá uno en Ajustes."


def _pdf_response(content: bytes, filename: str) -> HttpResponse:
    response = HttpResponse(content, content_type="application/pdf")
    response["Content-Disposition"] = f'inline; filename="{filename}"'
    return response


class LabelListView(PanelPermissionRequiredMixin, View):
    permission_required = OPERATE
    template = "labeling/list.html"

    def get(self, request):
        params = {k: request.GET.get(k, "") for k in ("q", "categoria", "estado")}
        qs = services.filter_codes(services.active_codes(), **params)
        page = Paginator(qs, PAGE_SIZE).get_page(request.GET.get("page"))
        query = request.GET.copy()
        query.pop("page", None)
        categories = (
            Product.objects.filter(is_active=True)
            .exclude(category="")
            .order_by("category")
            .values_list("category", flat=True)
            .distinct()
        )
        return render(
            request,
            self.template,
            {
                "page_obj": page,
                "rows": page.object_list,
                "paginator": page.paginator,
                "querystring": query.urlencode(),
                "filters": params,
                "categories": categories,
                "states": services.STATES,
                "progress": services.progress(),
                "sizes": LabelSize.objects.all(),
                "can_manage": request.user.has_perm(MANAGE),
            },
        )


class GenerateView(PanelPermissionRequiredMixin, View):
    permission_required = MANAGE

    def post(self, request):
        created, had = codes.assign_missing()
        audit.record(
            request.user, "labeling.codes_generated", request=request, generados=created, existian=had
        )
        if created:
            messages.success(
                request,
                f"{created} código{'s' if created != 1 else ''} generado{'s' if created != 1 else ''}. Ya existían {had}.",
            )
        else:
            messages.info(request, f"No había variantes sin código. Ya existían {had}.")
        return redirect("labeling:list")


class PdfView(PanelPermissionRequiredMixin, View):
    permission_required = OPERATE

    def post(self, request):
        back = reverse("labeling:list")
        ids = [int(i) for i in request.POST.getlist("ids") if _is_id(i)]
        base = services.active_codes()
        if ids:
            rows = list(base.filter(pk__in=ids[: services.PDF_LIMIT + 1]))
        elif request.POST.get("pendientes") != "1":
            messages.info(
                request, "Marcá al menos una etiqueta, o usá «Imprimir todo lo filtrado sin verificar»."
            )
            return redirect(back)
        else:
            rows = list(
                services.filter_codes(
                    base,
                    q=request.POST.get("q", ""),
                    categoria=request.POST.get("categoria", ""),
                    estado=request.POST.get("estado", ""),
                    pendientes=request.POST.get("pendientes") == "1",
                )[: services.PDF_LIMIT + 1]
            )
        if not rows:
            messages.info(request, "No hay etiquetas para imprimir con esa selección.")
            return redirect(back)
        if len(rows) > services.PDF_LIMIT:
            messages.error(
                request,
                f"Son demasiadas etiquetas para un solo archivo (máximo {services.PDF_LIMIT}). Filtrá por categoría.",
            )
            return redirect(back)
        size = _size_from(request)
        if size is None:
            messages.error(request, NO_SIZE)
            return redirect(back)
        content = services.print_labels(rows, size, request.user, request=request)
        return _pdf_response(content, "etiquetas-qr.pdf")


class ReprintView(PanelPermissionRequiredMixin, View):
    permission_required = OPERATE

    def post(self, request, pk):
        row = get_object_or_404(services.active_codes(), pk=pk)
        size = _size_from(request)
        if size is None:
            messages.error(request, NO_SIZE)
            return redirect("labeling:list")
        content = services.print_labels(
            [row],
            size,
            request.user,
            request=request,
            reason=(request.POST.get("reason") or "reimpresión").strip()[:120],
        )
        return _pdf_response(content, f"etiqueta-{row.code}.pdf")


class SettingsView(PanelPermissionRequiredMixin, View):
    permission_required = MANAGE
    template = "labeling/settings.html"

    def _context(self):
        rules = dict(PlacementRule.objects.values_list("category", "text"))
        used = set(
            Product.objects.filter(is_active=True)
            .exclude(category="")
            .values_list("category", flat=True)
            .distinct()
        )
        names = sorted(used | set(rules))
        return {
            "sizes": LabelSize.objects.all(),
            "placements": [{"category": n, "text": rules.get(n, ""), "in_use": n in used} for n in names],
        }

    def get(self, request):
        return render(request, self.template, self._context())

    def post(self, request):
        op = request.POST.get("op", "")
        if op == "add_size":
            try:
                width, height = int(request.POST.get("width", "")), int(request.POST.get("height", ""))
            except ValueError:
                width = height = 0
            name = " ".join(request.POST.get("name", "").split())[:40] or f"{width} x {height} mm"
            if not (20 <= width <= 200 and 15 <= height <= 200):
                messages.error(request, "El ancho y el alto tienen que estar entre 20 y 200 mm.")
            else:
                size = LabelSize.objects.create(name=name, width_mm=width, height_mm=height)
                audit.record(
                    request.user, "labeling.settings_changed", size, request=request, cambio="tamaño agregado"
                )
                messages.success(request, f"Tamaño «{size.name}» agregado.")
        elif op == "default":
            raw = request.POST.get("id", "")
            size = get_object_or_404(LabelSize, pk=int(raw) if _is_id(raw) else 0)
            LabelSize.objects.filter(is_default=True).exclude(pk=size.pk).update(is_default=False)
            LabelSize.objects.filter(pk=size.pk).update(is_default=True)
            audit.record(
                request.user, "labeling.settings_changed", size, request=request, cambio="tamaño por defecto"
            )
            messages.success(request, f"«{size.name}» es ahora el tamaño por defecto.")
        elif op == "placement":
            category = request.POST.get("category", "").strip()[:150]
            text = " ".join(request.POST.get("text", "").split())[:60]
            if category:
                if text:
                    PlacementRule.objects.update_or_create(category=category, defaults={"text": text})
                else:
                    PlacementRule.objects.filter(category=category).delete()
                audit.record(
                    request.user,
                    "labeling.settings_changed",
                    request=request,
                    cambio="lugar del envase",
                    categoria=category,
                    lugar=text,
                )
                messages.success(request, f"Lugar de «{category}» guardado.")
        return redirect("labeling:settings")


class ScanView(PanelPermissionRequiredMixin, TemplateView):
    permission_required = OPERATE
    template_name = "labeling/scan.html"


def _payload(row: VariantCode) -> dict:
    variant = row.variant
    images = variant.product.images or []
    return {
        "found": True,
        "code": row.code,
        "sku": variant.sku,
        "product": variant.product.name,
        "attributes": services.attribute_text(variant),
        "photo_url": (images[0].get("url", "") if images and isinstance(images[0], dict) else ""),
        "active": variant.is_active,
        "state": row.state,
        "state_label": services.STATES[row.state],
        "category": variant.product.category,
    }


class ResolveView(PanelPermissionRequiredMixin, View):
    permission_required = OPERATE

    def get(self, request):
        row = codes.find(request.GET.get("code", ""))
        if row is None:
            return JsonResponse({"found": False}, status=404)
        return JsonResponse(_payload(row))


class VerifyView(PanelPermissionRequiredMixin, View):
    permission_required = OPERATE

    def post(self, request):
        raw = request.POST.get("code", "")
        if not raw and request.content_type == "application/json":
            try:
                raw = json.loads(request.body or b"{}").get("code", "")
            except (ValueError, AttributeError):
                raw = ""
        if not isinstance(raw, str):
            raw = ""
        row = codes.find(raw)
        if row is None:
            return JsonResponse({"found": False}, status=404)
        if not row.variant.is_active:
            return JsonResponse(
                {
                    **_payload(row),
                    "error": "La variante está desactivada: esta etiqueta no corresponde a un producto activo.",
                },
                status=409,
            )
        newly = services.verify(row, request.user, request=request)
        return JsonResponse({**_payload(row), "newly_verified": newly, "progress": services.progress()})
