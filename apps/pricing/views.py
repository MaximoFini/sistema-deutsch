"""Pantallas de costos, rentabilidad, listas de precios y aumentos masivos (RC-03).

El costo solo lo ve quien tiene `pricing.view_cost`. Ninguna pantalla escribe precios en los canales.
"""

from datetime import timedelta

from django.contrib import messages
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from django.views.generic import TemplateView

from apps.accounts.mixins import PanelPermissionRequiredMixin
from apps.audit import services as audit
from apps.audit.models import AuditLog
from apps.catalog.models import Rubro, Variant
from apps.core.safe import to_int

from . import services
from .forms import AutomaticListForm, MassUpdateForm, VariantPricingForm
from .models import PriceList, PriceListItem, VariantCost, VariantPricing

PREVIEW_ROWS = 200
DUPLICATE_WINDOW = timedelta(minutes=10)


LOCKED_MESSAGE = (
    "Hoy los precios los carga Contabilium. Acá podés cargar costos, pero para cambiar precios, listas "
    "o hacer aumentos hay que pasar los precios al sistema (Sistema › Fuente de verdad)."
)


class PriceLockMixin:
    """Avisa en pantalla cuando los precios no son del sistema."""

    def get_context_data(self, **kwargs):
        return super().get_context_data(
            price_locked=not services.prices_editable(), locked_message=LOCKED_MESSAGE, **kwargs
        )


class CostListView(PriceLockMixin, PanelPermissionRequiredMixin, TemplateView):
    permission_required = "pricing.view_cost"
    template_name = "pricing/costs.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        get = self.request.GET
        qs = Variant.objects.filter(is_active=True).select_related("product", "product__rubro", "pricing")
        if q := get.get("q", "").strip():
            qs = qs.filter(sku__icontains=q) | qs.filter(product__name__icontains=q)
        if (rubro_id := to_int(get.get("rubro"))) is not None:
            qs = qs.filter(product__rubro_id=rubro_id)
        page = Paginator(qs.order_by("sku"), 50).get_page(get.get("page"))
        for v in page.object_list:
            v.profit = services.profitability(v)
        ctx.update(
            page=page,
            rubros=Rubro.objects.all(),
            filters={"q": get.get("q", ""), "rubro": get.get("rubro", "")},
        )
        return ctx


class VariantPricingView(PriceLockMixin, PanelPermissionRequiredMixin, TemplateView):
    permission_required = "pricing.view_cost"
    template_name = "pricing/variant.html"

    def get_variant(self):
        return get_object_or_404(Variant.objects.select_related("product"), pk=self.kwargs["pk"])

    def initial(self, variant):
        cost = services.current_cost(variant)
        pricing = VariantPricing.objects.filter(variant=variant).first()
        item = services.current_price(services.base_list(), variant) if services.base_list() else None
        return {
            "cost": cost.cost if cost else "",
            "margin_pct": pricing.margin_pct if pricing and pricing.margin_pct is not None else "",
            "vat_rate": pricing.vat_rate if pricing else 21,
            "price": item.price if item else "",
        }

    def get_context_data(self, form=None, **kwargs):
        ctx = super().get_context_data(**kwargs)
        variant = self.get_variant()
        ctx.update(
            variant=variant,
            form=form or VariantPricingForm(initial=self.initial(variant)),
            costs=VariantCost.objects.filter(variant=variant).select_related("changed_by")[:50],
            prices=PriceListItem.objects.filter(variant=variant)
            .select_related("price_list", "changed_by")
            .order_by("-valid_from", "-id")[:100],
            profit=services.profitability(variant),
            can_change=self.request.user.has_perm("pricing.change_pricing"),
        )
        return ctx

    def post(self, request, *args, **kwargs):
        if not request.user.has_perm("pricing.change_pricing"):
            from django.core.exceptions import PermissionDenied

            raise PermissionDenied
        variant = self.get_variant()
        form = VariantPricingForm(request.POST)
        if not form.is_valid():
            return self.render_to_response(self.get_context_data(form=form))
        d = form.cleaned_data
        plist = services.base_list()
        before = {k: str(v) for k, v in self.initial(variant).items()}
        locked = not services.prices_editable()
        if locked and (d.get("margin_pct") is not None or d.get("price") is not None):
            form.add_error(None, LOCKED_MESSAGE)
            return self.render_to_response(self.get_context_data(form=form))
        if d.get("cost") is not None:
            services.set_cost(variant, d["cost"], user=request.user)
        if not locked:
            services.save_pricing(
                variant, margin_pct=d.get("margin_pct"), vat_rate=d["vat_rate"], user=request.user
            )
        if not locked and d.get("margin_pct") is None and d.get("price") is not None and plist:
            services.set_price(
                plist, variant, d["price"], vat_rate=d["vat_rate"], user=request.user, reason="Carga manual"
            )
        audit.record(
            request.user, "pricing.variant_changed", variant, request=request, before=before,
            after={k: str(v) for k, v in d.items() if v is not None},
        )  # fmt: skip
        messages.success(request, "Guardamos el costo y el precio.")
        return redirect("pricing:variant", pk=variant.pk)


class ListsView(PriceLockMixin, PanelPermissionRequiredMixin, TemplateView):
    permission_required = "pricing.view_cost"
    template_name = "pricing/lists.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update(
            lists=PriceList.objects.select_related("base_list").order_by("code"),
            all_lists=PriceList.objects.all(),
            can_change=self.request.user.has_perm("pricing.change_pricing"),
        )
        return ctx

    def post(self, request, *args, **kwargs):
        if not request.user.has_perm("pricing.change_pricing"):
            from django.core.exceptions import PermissionDenied

            raise PermissionDenied
        if not services.prices_editable():
            messages.error(request, LOCKED_MESSAGE)
            return redirect("pricing:lists")
        form = AutomaticListForm(request.POST)
        if not form.is_valid():
            messages.error(request, "; ".join(e for errs in form.errors.values() for e in errs))
            return redirect("pricing:lists")
        plist, base, pct = (
            form.cleaned_data["price_list"],
            form.cleaned_data["base_list"],
            form.cleaned_data["auto_pct"],
        )
        try:
            services.validate_automatic_list(plist, base, pct)
            if base is not None and plist.automatic_lists.exists():
                raise ValueError("Esa lista es base de otra lista automática: primero soltá la otra.")
        except ValueError as exc:
            messages.error(request, str(exc))
            return redirect("pricing:lists")
        before = {"base": str(plist.base_list or ""), "pct": str(plist.auto_pct or "")}
        plist.base_list, plist.auto_pct = base, (pct if base else None)
        plist.save(update_fields=["base_list", "auto_pct", "updated_at"])
        changed = services.recalculate_automatic_list(plist, user=request.user) if plist.is_automatic else 0
        audit.record(request.user, "pricing.list_changed", plist, request=request, before=before,
                     after={"base": str(base or ""), "pct": str(plist.auto_pct or ""), "precios_recalculados": changed})  # fmt: skip
        messages.success(
            request,
            f"Guardamos la lista. Se recalcularon {changed} precios." if changed else "Guardamos la lista.",
        )
        return redirect("pricing:lists")


class MassUpdateView(PriceLockMixin, PanelPermissionRequiredMixin, TemplateView):
    permission_required = "pricing.mass_update_prices"
    template_name = "pricing/mass_update.html"

    def get_context_data(self, form=None, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.setdefault("form", form or MassUpdateForm())
        return ctx

    def post(self, request, *args, **kwargs):
        form = MassUpdateForm(request.POST)
        if not form.is_valid():
            return self.render_to_response(self.get_context_data(form=form))
        d = form.cleaned_data
        if d["target"] == "price" and not services.prices_editable():
            form.add_error(None, LOCKED_MESSAGE)
            return self.render_to_response(self.get_context_data(form=form))
        try:
            changes = services.mass_changes(
                form.variants(),
                target=d["target"],
                mode=d["mode"],
                value=d["value"],
                price_list=d.get("price_list"),
            )
        except ValueError as exc:
            form.add_error(None, str(exc))
            return self.render_to_response(self.get_context_data(form=form))
        digest = services.changes_hash(
            changes, target=d["target"], mode=d["mode"], value=d["value"], price_list=d.get("price_list")
        )
        if request.POST.get("confirm") != "1":  # vista previa: no escribe nada
            return self.render_to_response(
                self.get_context_data(
                    form=form,
                    changes=changes[:PREVIEW_ROWS],
                    total=len(changes),
                    more=max(0, len(changes) - PREVIEW_ROWS),
                    change_hash=digest,
                    reprice_count=services.cost_change_reprices(changes)
                    if d["target"] == "cost" and services.prices_editable()
                    else 0,
                )
            )
        if request.POST.get("change_hash") != digest:
            form.add_error(
                None,
                "Los precios o costos cambiaron desde la vista previa (o no la viste). Revisá la vista "
                "previa de nuevo antes de confirmar.",
            )
            return self.render_to_response(self.get_context_data(form=form))
        since = timezone.now() - DUPLICATE_WINDOW
        if AuditLog.objects.filter(
            action="pricing.mass_update", created_at__gte=since, after__hash=digest
        ).exists():
            form.add_error(None, "Ese mismo aumento ya se aplicó hace menos de 10 minutos. No lo repetimos.")
            return self.render_to_response(self.get_context_data(form=form))
        label = f"Aumento masivo {d['value']:g}{' %' if d['mode'] == 'percent' else ''}"
        count = services.apply_mass_changes(
            changes, target=d["target"], price_list=d.get("price_list"), user=request.user, label=label
        )
        audit.record(
            request.user, "pricing.mass_update", None, request=request,
            after={"sobre": d["target"], "modo": d["mode"], "valor": str(d["value"]), "productos": count, "hash": digest},
        )  # fmt: skip
        messages.success(request, f"Aplicamos el cambio a {count} variantes.")
        return redirect("pricing:mass_update")
