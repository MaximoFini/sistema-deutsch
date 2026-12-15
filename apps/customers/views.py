"""Ficha comercial y fiscal del cliente (RC-03)."""

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect
from django.views.generic import TemplateView

from apps.accounts.mixins import PanelPermissionRequiredMixin
from apps.audit import services as audit
from apps.core import sources
from apps.core.safe import to_int

from . import padron
from .forms import ADDRESS_FIELDS, CustomerForm
from .models import Customer, sellers

PADRON_TO_FORM = {
    "legal_name": "legal_name",
    "trade_name": "trade_name",
    "vat_condition": "vat_condition",
    **{name: name for name in ADDRESS_FIELDS},
}


class CustomerListView(PanelPermissionRequiredMixin, TemplateView):
    permission_required = "customers.view_customer"
    template_name = "customers/list.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        get = self.request.GET
        qs = Customer.objects.select_related("seller", "price_list")
        if q := get.get("q", "").strip():
            qs = qs.filter(
                Q(legal_name__icontains=q) | Q(trade_name__icontains=q) | Q(tax_id__icontains=q)
                | Q(email__icontains=q) | Q(internal_code__icontains=q)
            )  # fmt: skip
        seller_id = to_int(get.get("vendedor"))
        if seller_id is not None:
            qs = qs.filter(seller_id=seller_id)
        page = Paginator(qs.order_by("legal_name"), 50).get_page(get.get("page"))

        ctx.update(
            page=page, filters={"q": get.get("q", ""), "vendedor": get.get("vendedor", "") if seller_id is not None else ""},
            sellers=sellers(),
        )  # fmt: skip
        return ctx


class CustomerFormView(PanelPermissionRequiredMixin, TemplateView):
    permission_required = "customers.change_customer"
    template_name = "customers/form.html"

    def get_object(self):
        return get_object_or_404(Customer, pk=self.kwargs["pk"]) if self.kwargs.get("pk") else None

    def get_context_data(self, form=None, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update(form=form or CustomerForm(instance=self.get_object()), customer=self.get_object())
        return ctx

    def post(self, request, *args, **kwargs):
        obj = self.get_object()
        if "consultar_arca" in request.POST:
            result = padron.lookup(request.POST.get("tax_id", ""))
            initial = {k: v for k, v in request.POST.items() if k != "csrfmiddlewaretoken"}
            if result.found:
                for source, target in PADRON_TO_FORM.items():
                    if result.data.get(source):
                        initial[target] = result.data[source]
                initial["tax_id_type"] = Customer.TaxIdType.CUIT
                messages.success(request, result.message)
            else:
                messages.warning(request, result.message)
            return self.render_to_response(
                self.get_context_data(form=CustomerForm(initial=initial, instance=obj))
            )
        form = CustomerForm(request.POST, instance=obj)
        if not form.is_valid():
            return self.render_to_response(self.get_context_data(form=form))
        before = (
            {f: str(getattr(obj, f)) for f in form.changed_data if obj and hasattr(obj, f)} if obj else None
        )
        customer = form.save()
        audit.record(
            request.user, "customer.updated" if obj else "customer.created", customer, request=request,
            before=before, after={f: str(form.cleaned_data[f]) for f in form.changed_data},
        )  # fmt: skip
        messages.success(request, "Guardamos la ficha del cliente.")
        return redirect("customers:edit", pk=customer.pk)


class CustomerCreateView(CustomerFormView):
    permission_required = "customers.add_customer"

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and not sources.is_owned_by_system("customer"):
            messages.warning(
                request,
                "Hoy los clientes se cargan en Contabilium. Cuando el sistema sea la fuente se podrán crear acá.",
            )
            return redirect("customers:list")
        return super().dispatch(request, *args, **kwargs)
