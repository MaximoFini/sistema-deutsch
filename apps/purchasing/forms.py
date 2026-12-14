from decimal import Decimal

from django import forms

from apps.core.company import validate_cuit
from apps.core.models import CURRENCY_CHOICES
from apps.inventory.models import Warehouse

from .constants import DOC_TYPE_CHOICES, DUE_DAYS_CHOICES, PROVINCES, RUBROS
from .models import Purchase, PurchaseCategory, Supplier
from .numbers import ArDecimalField as DecimalText

ATTACHMENT_MAX_BYTES = 5 * 1024 * 1024
ATTACHMENT_SIGNATURES = {
    ".pdf": (b"%PDF",),
    ".jpg": (b"\xff\xd8\xff",),
    ".jpeg": (b"\xff\xd8\xff",),
    ".png": (b"\x89PNG\r\n\x1a\n",),
}
PROVINCE_CHOICES = [("", "—")] + [(p, p) for p in PROVINCES]


def clean_tags(text: str) -> list[str]:
    return [t.strip() for t in (text or "").split(",") if t.strip()]


class SupplierForm(forms.ModelForm):
    tags_text = forms.CharField(label="Etiquetas (separadas por coma)", required=False)
    opening_balance = DecimalText("El saldo inicial", label="Saldo inicial", required=False, initial="0")
    province = forms.ChoiceField(label="Provincia", choices=PROVINCE_CHOICES, required=False)
    due_days = forms.TypedChoiceField(
        label="Plazo de pago",
        choices=[("", "Sin plazo")] + [(str(d), label) for d, label in DUE_DAYS_CHOICES],
        coerce=int,
        empty_value=None,
        required=False,
    )

    class Meta:
        model = Supplier
        fields = [
            "legal_name", "trade_name", "internal_code", "tax_id_type", "tax_id", "vat_condition", "personeria",
            "email", "phone", "street", "city", "province", "postal_code", "due_days", "opening_balance",
            "notes", "is_active",
        ]  # fmt: skip

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["legal_name"].required = True
        self.fields["tax_id"].required = True
        if self.instance.pk and not self.is_bound:
            self.initial.setdefault("tags_text", ", ".join(self.instance.tags or []))
            self.initial["opening_balance"] = f"{self.instance.opening_balance:.2f}".replace(".", ",")
            self.initial["due_days"] = str(self.instance.due_days or "")
        if self.instance.pk is None:
            self.fields["is_active"].initial = True

    def clean_opening_balance(self):
        return self.cleaned_data.get("opening_balance") or Decimal(0)

    def clean(self):
        data = super().clean()
        kind, number = data.get("tax_id_type"), (data.get("tax_id") or "").strip()
        if number:
            if kind == Supplier.TaxIdType.CUIT:
                try:
                    number = validate_cuit(number)
                except forms.ValidationError as exc:
                    self.add_error("tax_id", exc)
                    return data
                if len(number) != 11:
                    self.add_error("tax_id", "El CUIT tiene 11 dígitos.")
            else:
                number = "".join(ch for ch in number if ch.isdigit())
                if not 7 <= len(number) <= 8:
                    self.add_error("tax_id", "El DNI tiene 7 u 8 dígitos.")
            data["tax_id"] = number
            clash = Supplier.objects.filter(tax_id_type=kind, tax_id=number).exclude(pk=self.instance.pk)
            if clash.exists():
                self.add_error("tax_id", f"Ya existe el proveedor «{clash.first()}» con ese documento.")
        if kind == Supplier.TaxIdType.DNI and data.get("vat_condition") == Supplier.VatCondition.RI:
            self.add_error("tax_id_type", "Un proveedor responsable inscripto se identifica con CUIT.")
        return data

    def save(self, commit=True):
        supplier = super().save(commit=False)
        supplier.tax_id = self.cleaned_data.get("tax_id", supplier.tax_id)
        supplier.tags = clean_tags(self.cleaned_data.get("tags_text", ""))
        if commit:
            supplier.save()
        return supplier


class SupplierImportForm(forms.Form):
    file = forms.FileField(label="Archivo CSV de proveedores")

    def clean_file(self):
        upload = self.cleaned_data["file"]
        if upload.size > 1_000_000:
            raise forms.ValidationError("El archivo pesa más de 1 MB.")
        return upload


class CategoryForm(forms.ModelForm):
    class Meta:
        model = PurchaseCategory
        fields = ["name"]


class PurchaseForm(forms.Form):
    """Encabezado e importes de la compra. Las líneas y las percepciones de IIBB llegan como listas aparte."""

    supplier = forms.ModelChoiceField(Supplier.objects.none(), label="Proveedor")
    doc_type = forms.ChoiceField(
        label="Tipo de comprobante", choices=[("", "Elegí el tipo")] + DOC_TYPE_CHOICES
    )
    number = forms.CharField(
        label="Número",
        max_length=13,
        help_text="Punto de venta y número, hasta 13 caracteres. Ej.: 0001-00001234.",
    )
    issued_on = forms.DateField(
        label="Fecha de emisión", widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")
    )
    accounting_date = forms.DateField(
        label="Fecha contable", widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")
    )
    due_1 = forms.DateField(
        label="Primer vencimiento",
        required=False,
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
    )
    due_2 = forms.DateField(
        label="Segundo vencimiento",
        required=False,
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
    )
    currency = forms.ChoiceField(label="Moneda", choices=CURRENCY_CHOICES, initial="ARS")
    exchange_rate = DecimalText("El tipo de cambio", label="Tipo de cambio", initial="1")
    taxed_2_5 = DecimalText("El gravado al 2,5 %", label="Gravado 2,5 %", required=False)
    taxed_5 = DecimalText("El gravado al 5 %", label="Gravado 5 %", required=False)
    taxed_10_5 = DecimalText("El gravado al 10,5 %", label="Gravado 10,5 %", required=False)
    taxed_21 = DecimalText("El gravado al 21 %", label="Gravado 21 %", required=False)
    taxed_27 = DecimalText("El gravado al 27 %", label="Gravado 27 %", required=False)
    untaxed = DecimalText("El no gravado", label="No gravado", required=False)
    exempt = DecimalText("El exento", label="Exento", required=False)
    undiscriminated = DecimalText(
        "El importe", label="Importe", required=False, help_text="Este tipo de comprobante no discrimina IVA."
    )
    global_discount = DecimalText("El descuento global", label="Descuento global", required=False)
    vat_amount = DecimalText(
        "El IVA",
        label="IVA",
        required=False,
        help_text="Se calcula solo (apretá «Calcular»). Podés corregirlo hasta $1.",
    )
    vat_perception = DecimalText("La percepción de IVA", label="Percepción de IVA", required=False)
    rg5329 = DecimalText("La percepción RG 5329", label="Percepción IVA RG 5329/2023", required=False)
    national_tax = DecimalText("Los impuestos nacionales", label="Impuestos nacionales", required=False)
    municipal_tax = DecimalText("Los impuestos municipales", label="Impuestos municipales", required=False)
    internal_tax = DecimalText("Los impuestos internos", label="Impuestos internos", required=False)
    other_tax = DecimalText("Otros impuestos", label="Otros impuestos", required=False)
    rubro = forms.ChoiceField(label="Rubro", choices=[("", "—")] + RUBROS, required=False)
    category = forms.ModelChoiceField(
        PurchaseCategory.objects.none(), label="Categoría", required=False, empty_label="—"
    )
    notes = forms.CharField(label="Observaciones", required=False, widget=forms.Textarea(attrs={"rows": 3}))
    warehouse = forms.ModelChoiceField(
        Warehouse.objects.none(), label="Depósito", required=False, empty_label="Elegí el depósito"
    )
    discount_mode = forms.ChoiceField(
        label="Descuentos D1, D2 y D3",
        choices=Purchase.DiscountMode.choices,
        initial=Purchase.DiscountMode.ACCUMULATE,
        required=False,
    )
    attachment = forms.FileField(label="Foto o PDF del comprobante", required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["supplier"].queryset = Supplier.objects.filter(is_active=True).order_by("legal_name")
        self.fields["category"].queryset = PurchaseCategory.objects.filter(is_active=True)
        self.fields["warehouse"].queryset = Warehouse.objects.filter(is_active=True).order_by("name")
        self.fields["discount_mode"].required = False

    def clean_attachment(self):
        upload = self.cleaned_data.get("attachment")
        if not upload:
            return upload
        name = upload.name.lower()
        ext = next((e for e in ATTACHMENT_SIGNATURES if name.endswith(e)), None)
        if ext is None:
            raise forms.ValidationError("Subí una foto (JPG o PNG) o un PDF.")
        if upload.size > ATTACHMENT_MAX_BYTES:
            raise forms.ValidationError("El archivo pesa más de 5 MB.")
        head = upload.read(8)
        upload.seek(0)
        if not any(head.startswith(sig) for sig in ATTACHMENT_SIGNATURES[ext]):
            raise forms.ValidationError("El contenido del archivo no coincide con su extensión.")
        return upload

    def fields_dict(self) -> dict:
        """Valores limpios listos para el servicio (los vacíos de importes quedan en 0)."""
        d = self.cleaned_data
        out = {k: v for k, v in d.items() if k not in ("supplier", "attachment")}
        for name, field in self.fields.items():
            if isinstance(field, DecimalText) and name != "vat_amount":
                out[name] = d.get(name) or Decimal(0)
        out["vat_amount"] = d.get("vat_amount")
        out["discount_mode"] = d.get("discount_mode") or Purchase.DiscountMode.ACCUMULATE
        return out
