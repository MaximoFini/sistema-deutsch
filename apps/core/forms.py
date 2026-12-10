from django import forms

from .company import validate_cuit, validate_logo
from .models import CompanySettings


class CompanyForm(forms.ModelForm):
    cuit = forms.CharField(label="CUIT", max_length=14, required=False, help_text="Con o sin guiones.")
    confirm_vat_change = forms.BooleanField(
        label="Confirmo que cambió la condición frente al IVA de la empresa",
        required=False,
        help_text="Cambia cómo se emiten los comprobantes (por ejemplo, factura A o C). Queda registrado en la auditoría.",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["price_rounding"].required = False

    class Meta:
        model = CompanySettings
        fields = [
            "legal_name", "trade_name", "cuit", "vat_condition", "personeria", "activity_start",
            "iibb_number", "fiscal_street", "fiscal_city", "fiscal_province", "fiscal_postal_code",
            "email", "phone", "logo", "default_due_days", "price_decimals", "stock_decimals", "rounding", "price_rounding",
        ]  # fmt: skip
        widgets = {"activity_start": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}

    def clean_cuit(self):
        return validate_cuit(self.cleaned_data.get("cuit", ""))

    def clean_logo(self):
        logo = self.cleaned_data.get("logo")
        if logo and hasattr(logo, "size") and not getattr(logo, "_committed", False):
            validate_logo(logo)
        return logo

    def clean_price_rounding(self):
        return self.cleaned_data.get("price_rounding") or 0

    def clean_price_decimals(self):
        value = self.cleaned_data["price_decimals"]
        if value > 4:
            raise forms.ValidationError("Los precios admiten hasta 4 decimales.")
        return value

    def clean_stock_decimals(self):
        value = self.cleaned_data["stock_decimals"]
        if value > 3:
            raise forms.ValidationError("El stock admite hasta 3 decimales.")
        return value

    def clean(self):
        data = super().clean()
        if (
            self.instance.pk
            and "vat_condition" in data
            and data["vat_condition"] != self.instance.vat_condition
            and not data.get("confirm_vat_change")
        ):
            self.add_error(
                "confirm_vat_change",
                "Cambiaste la condición frente al IVA: tildá la confirmación para guardar.",
            )
        return data
