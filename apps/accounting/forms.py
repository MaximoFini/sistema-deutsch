from decimal import Decimal, InvalidOperation

from django import forms

from .models import Account, AccountingSettings, CostCenter

MANUAL_ROWS = 8


class AccountForm(forms.ModelForm):
    class Meta:
        model = Account
        fields = ["code", "name", "parent", "allows_manual", "is_active"]
        labels = {"allows_manual": "Admite asiento manual", "is_active": "Activa", "parent": "Cuenta madre"}

    def clean_parent(self):
        parent = self.cleaned_data.get("parent")
        if parent and parent.lines.exists():
            raise forms.ValidationError("Esa cuenta ya tiene movimientos: no puede pasar a ser carpeta.")
        if parent and self.instance.pk and parent.pk == self.instance.pk:
            raise forms.ValidationError("Una cuenta no puede ser madre de sí misma.")
        return parent


class SettingsForm(forms.ModelForm):
    class Meta:
        model = AccountingSettings
        fields = ["restriction_date", "fiscal_year_end"]
        widgets = {
            "restriction_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "fiscal_year_end": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        }


class CostCenterForm(forms.ModelForm):
    class Meta:
        model = CostCenter
        fields = ["name", "parent", "order"]
        labels = {"parent": "Centro (vacío si es un centro nuevo)", "order": "Orden"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["parent"].queryset = CostCenter.objects.filter(parent__isnull=True)
        self.fields["parent"].required = False


class ManualEntryForm(forms.Form):
    date = forms.DateField(label="Fecha", widget=forms.DateInput(attrs={"type": "date"}))
    description = forms.CharField(label="Leyenda", max_length=300)
    as_template = forms.BooleanField(
        label="Guardar como asiento modelo (no suma a los saldos)", required=False
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        accounts = Account.objects.filter(is_active=True, allows_manual=True).order_by("code")
        accounts = [a for a in accounts if a.is_postable]
        choices = [("", "—")] + [(a.pk, str(a)) for a in accounts]
        centers = [("", "—")] + [(c.pk, str(c)) for c in CostCenter.objects.all()]
        for i in range(MANUAL_ROWS):
            self.fields[f"account_{i}"] = forms.ChoiceField(label="Cuenta", choices=choices, required=False)
            self.fields[f"debit_{i}"] = forms.CharField(label="Debe", required=False)
            self.fields[f"credit_{i}"] = forms.CharField(label="Haber", required=False)
            self.fields[f"center_{i}"] = forms.ChoiceField(label="Centro", choices=centers, required=False)

    def rows(self):
        return [
            {k: self[f"{k}_{i}"] for k in ("account", "debit", "credit", "center")}
            for i in range(MANUAL_ROWS)
        ]

    def clean(self):
        data = super().clean()
        lines = []
        for i in range(MANUAL_ROWS):
            pk = data.get(f"account_{i}")
            if not pk:
                continue
            amounts = []
            for key in ("debit", "credit"):
                raw = (data.get(f"{key}_{i}") or "0").strip()
                if "," in raw:  # 1.234,56 → 1234.56
                    raw = raw.replace(".", "").replace(",", ".")
                try:
                    amounts.append(Decimal(raw))
                except InvalidOperation:
                    raise forms.ValidationError(f"Fila {i + 1}: el importe no es un número.") from None
            center = (
                CostCenter.objects.filter(pk=data.get(f"center_{i}")).first()
                if data.get(f"center_{i}")
                else None
            )
            lines.append((Account.objects.get(pk=pk), amounts[0], amounts[1], center))
        data["lines"] = lines
        return data
