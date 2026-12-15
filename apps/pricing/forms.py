from decimal import Decimal

from django import forms

from apps.catalog.models import Rubro
from apps.core.safe import MAX_MONEY, to_decimal
from apps.purchasing.models import Supplier
from apps.purchasing.numbers import parse_ar

from .models import PriceList


def parse_decimal(raw, label="El valor") -> Decimal:
    """Formato argentino: 1.234,56 · 1234,56 · 1234.56 · 1.500 (= mil quinientos). Ver `parse_ar`."""
    return parse_ar(raw, label)


MARGIN_MAX = Decimal("99999")  # el campo guarda hasta 99999,99
PERCENT_MIN, PERCENT_MAX = Decimal("-100"), Decimal("1000")


class DecimalText(forms.CharField):
    def __init__(self, label_text="El valor", **kwargs):
        self.label_text = label_text
        super().__init__(**kwargs)

    def to_python(self, value):
        value = super().to_python(value)
        return parse_decimal(value, self.label_text) if value else None


class VariantPricingForm(forms.Form):
    cost = DecimalText("El costo", label="Costo sin IVA", required=False)
    margin_pct = DecimalText("La rentabilidad", label="Rentabilidad %", required=False)
    vat_rate = DecimalText("La alícuota", label="IVA %", required=True, initial="21")
    price = DecimalText("El precio", label="Precio con IVA (lista minorista)", required=False)

    def clean(self):
        data = super().clean()
        for name, top in (("cost", MAX_MONEY), ("price", MAX_MONEY), ("margin_pct", MARGIN_MAX)):
            value = data.get(name)
            if value is not None and to_decimal(value, maximum=top, allow_negative=True) is None:
                self.add_error(name, "El valor es demasiado grande.")
                data[name] = None
        for name in ("cost", "margin_pct"):
            if data.get(name) is not None and data[name] < 0:
                self.add_error(name, "No puede ser negativo.")
        if data.get("vat_rate") is not None and not (0 <= data["vat_rate"] <= 100):
            self.add_error("vat_rate", "La alícuota va de 0 a 100.")
        if data.get("price") is not None and data["price"] < 0:
            self.add_error("price", "No puede ser negativo.")
        return data


class AutomaticListForm(forms.Form):
    price_list = forms.ModelChoiceField(PriceList.objects.all(), widget=forms.HiddenInput)
    base_list = forms.ModelChoiceField(
        PriceList.objects.all(), required=False, label="Lista base", empty_label="— Lista de carga manual —"
    )
    auto_pct = DecimalText("El porcentaje", label="Porcentaje sobre la base", required=False)


class MassUpdateForm(forms.Form):
    target = forms.ChoiceField(
        label="Qué cambiar", choices=[("price", "Precio"), ("cost", "Costo")], initial="price"
    )
    price_list = forms.ModelChoiceField(
        PriceList.objects.filter(is_active=True), required=False, label="Lista"
    )
    mode = forms.ChoiceField(
        label="Cómo", choices=[("percent", "Porcentaje"), ("amount", "Monto fijo")], initial="percent"
    )
    value = DecimalText("El valor", label="Valor (negativo para descontar)")
    rubro = forms.ModelChoiceField(Rubro.objects.all(), required=False, label="Rubro", empty_label="Todos")
    sku = forms.CharField(label="SKU contiene", required=False)
    name = forms.CharField(label="Nombre contiene", required=False)
    supplier = forms.ModelChoiceField(
        Supplier.objects.filter(is_active=True),
        required=False,
        label="Proveedor",
        empty_label="Todos",
        help_text="Solo los productos que le compraste a ese proveedor (según las compras cargadas).",
    )

    def clean_value(self):
        value = self.cleaned_data.get("value")
        if value is None:
            return value
        if to_decimal(value, allow_negative=True) is None:
            raise forms.ValidationError("El valor es demasiado grande.")
        return value

    def clean(self):
        data = super().clean()
        value, mode = data.get("value"), data.get("mode")
        if value is not None and mode == "percent" and not (PERCENT_MIN < value <= PERCENT_MAX):
            self.add_error("value", "El porcentaje tiene que ser mayor a -100 y como mucho 1000.")
        if data.get("target") == "price":
            plist = data.get("price_list")
            if plist is None:
                self.add_error("price_list", "Elegí la lista.")
            elif plist.is_automatic:
                self.add_error("price_list", "Una lista automática no se edita: se recalcula sola.")
        if not any([data.get("rubro"), data.get("sku"), data.get("name"), data.get("supplier")]):
            raise forms.ValidationError(
                "Poné al menos un filtro (rubro, SKU, nombre o proveedor) para no tocar todo el catálogo."
            )
        return data

    def variants(self):
        from apps.catalog.models import Variant

        d = self.cleaned_data
        qs = Variant.objects.filter(is_active=True).select_related("product").order_by("sku")
        if d.get("rubro"):
            qs = qs.filter(product__rubro__in=[d["rubro"], *d["rubro"].children.all()])
        if d.get("sku"):
            qs = qs.filter(sku__icontains=d["sku"].strip())
        if d.get("name"):
            qs = qs.filter(product__name__icontains=d["name"].strip())
        if d.get("supplier"):
            from apps.purchasing.services import variant_ids_bought_from

            qs = qs.filter(pk__in=variant_ids_bought_from(d["supplier"]))  # RC-09
        return qs
