from django import forms

from .models import StockAdjustment, Warehouse


class WarehouseForm(forms.ModelForm):
    class Meta:
        model = Warehouse
        fields = ["code", "name", "address", "contact_phone", "contact_email", "is_default"]

    def clean_code(self):
        return self.cleaned_data["code"].strip().upper()

    def clean_is_default(self):
        value = self.cleaned_data["is_default"]
        if value and self.instance.pk and not self.instance.is_active:
            raise forms.ValidationError(
                "Un depósito inactivo no puede ser el de reservas: activalo primero o elegí otro."
            )
        if not value and self.instance.pk and self.instance.is_default:
            raise forms.ValidationError("Para cambiar el depósito de reservas, marcá otro como por defecto.")
        return value


class _LinesMixin(forms.Form):
    lines = forms.CharField(
        label="Productos",
        required=False,
        widget=forms.Textarea(attrs={"rows": 8, "placeholder": "SKU;cantidad\nBUZ-1;12"}),
        help_text="Una línea por producto: el SKU, un punto y coma y la cantidad. También podés subir un CSV.",
    )
    csv_file = forms.FileField(label="o subir un archivo CSV", required=False)
    reference = forms.CharField(label="Referencia", max_length=100, required=False)
    notes = forms.CharField(label="Observaciones", max_length=255, required=False)

    MAX_UPLOAD_BYTES = 1_000_000

    def clean_csv_file(self):
        upload = self.cleaned_data.get("csv_file")
        if upload and upload.size > self.MAX_UPLOAD_BYTES:
            raise forms.ValidationError("El archivo es demasiado grande (máximo 1 MB).")
        return upload

    def clean_lines(self):
        text = self.cleaned_data.get("lines", "")
        if len(text) > self.MAX_UPLOAD_BYTES:
            raise forms.ValidationError("El texto es demasiado largo (máximo 1 MB).")
        return text

    def content(self) -> str:
        upload = self.cleaned_data.get("csv_file")
        if upload:
            return upload.read().decode("utf-8-sig", errors="replace")
        return self.cleaned_data.get("lines", "")

    def clean(self):
        data = super().clean()
        if not (data.get("lines") or data.get("csv_file")):
            raise forms.ValidationError("Cargá los productos o subí un archivo.")
        return data


class AdjustForm(_LinesMixin):
    warehouse = forms.ModelChoiceField(label="Depósito", queryset=Warehouse.objects.none())
    mode = forms.ChoiceField(label="Modo", choices=StockAdjustment.Mode.choices, initial="replace")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["warehouse"].queryset = Warehouse.objects.filter(is_active=True).order_by("name")


class TransferForm(_LinesMixin):
    origin = forms.ModelChoiceField(label="Depósito de origen", queryset=Warehouse.objects.none())
    destination = forms.ModelChoiceField(label="Depósito de destino", queryset=Warehouse.objects.none())

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        qs = Warehouse.objects.filter(is_active=True).order_by("name")
        self.fields["origin"].queryset = qs
        self.fields["destination"].queryset = qs
