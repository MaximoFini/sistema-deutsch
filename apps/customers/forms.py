from django import forms

from apps.core import sources

from .models import Address, Customer, sellers
from .rules import check_document

FISCAL_FIELDS = [
    "legal_name", "trade_name", "tax_id_type", "tax_id", "vat_condition", "personeria",
    "email", "billing_email", "phone", "street", "number", "floor", "city", "province", "postal_code",
]  # fmt: skip
ADDRESS_FIELDS = ["street", "number", "floor", "city", "province", "postal_code"]


class CustomerForm(forms.ModelForm):
    street = forms.CharField(label="Calle", required=False)
    number = forms.CharField(label="Número", required=False)
    floor = forms.CharField(label="Piso / depto", required=False)
    city = forms.CharField(label="Localidad", required=False)
    province = forms.CharField(label="Provincia", required=False)
    postal_code = forms.CharField(label="Código postal", required=False)
    tags_text = forms.CharField(label="Etiquetas (separadas por coma)", required=False)

    class Meta:
        model = Customer
        fields = [
            "legal_name", "trade_name", "tax_id_type", "tax_id", "vat_condition", "personeria", "internal_code",
            "email", "billing_email", "phone", "kind", "price_list", "fixed_discount_pct", "due_days", "seller",
            "credit_enabled", "credit_limit", "is_active",
        ]  # fmt: skip

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["seller"].queryset = sellers()
        self.fields["legal_name"].required = True
        self.fiscal_locked = not sources.is_owned_by_system("customer")
        if self.fiscal_locked:
            # Los datos fiscales los carga Contabilium: acá solo se editan los datos comerciales internos.
            for name in FISCAL_FIELDS:
                self.fields[name].disabled = True
                self.fields[name].required = False
        instance = self.instance
        if instance.pk and not self.is_bound:
            address = instance.addresses.filter(kind=Address.Kind.FISCAL).first()
            if address:
                for name in ADDRESS_FIELDS:
                    self.initial.setdefault(name, getattr(address, name))
            self.initial.setdefault("tags_text", ", ".join(instance.tags or []))

    def clean_fixed_discount_pct(self):
        value = self.cleaned_data["fixed_discount_pct"]
        if value is None or not (0 <= value <= 100):
            raise forms.ValidationError("El descuento va de 0 a 100 %.")
        return value

    def clean(self):
        data = super().clean()
        if self.fiscal_locked:
            return data
        reason = check_document(
            vat_condition=data.get("vat_condition"),
            tax_id_type=data.get("tax_id_type"),
            personeria=data.get("personeria"),
            tax_id=data.get("tax_id", ""),
        )
        if reason:
            self.add_error("tax_id_type", reason)
        if (data.get("street") or data.get("city")) and not data.get("province"):
            self.add_error("province", "Elegí la provincia.")
        return data

    def save(self, commit=True):
        customer = super().save(commit=False)
        customer.tags = [t.strip() for t in self.cleaned_data.get("tags_text", "").split(",") if t.strip()]
        if commit:
            customer.save()
            values = {name: self.cleaned_data.get(name, "") for name in ADDRESS_FIELDS}
            if not self.fiscal_locked and any(values.values()):
                Address.objects.update_or_create(
                    customer=customer, kind=Address.Kind.FISCAL,
                    defaults={**values, "street": values["street"] or "—", "city": values["city"] or "—"},
                )  # fmt: skip
        return customer
