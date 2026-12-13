from django import forms
from django.utils import timezone

from .models import Concept, Movement, TreasuryAccount


def _date_widget():
    return forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")


class AccountForm(forms.ModelForm):
    class Meta:
        model = TreasuryAccount
        fields = [
            "kind", "name", "bank_name", "account_number", "opening_balance", "opening_date",
            "ledger_account_code", "notes", "is_active",
        ]  # fmt: skip
        widgets = {"opening_date": _date_widget(), "notes": forms.Textarea(attrs={"rows": 2})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk and self.instance.movements.exists():
            for name in ("opening_balance", "opening_date"):  # el saldo de partida no se toca con movimientos
                self.fields[name].disabled = True
                self.fields[name].help_text = "Ya tiene movimientos: el saldo inicial no se cambia."


class ConceptForm(forms.ModelForm):
    class Meta:
        model = Concept
        fields = ["name"]
        labels = {"name": "Nombre del concepto"}


class MovementForm(forms.Form):
    account = forms.ModelChoiceField(label="Cuenta", queryset=TreasuryAccount.objects.none())
    date = forms.DateField(label="Fecha", widget=_date_widget())
    direction = forms.ChoiceField(label="Tipo", choices=Movement.Direction.choices)
    amount = forms.DecimalField(label="Importe", max_digits=14, decimal_places=2, min_value=0)
    concept = forms.ModelChoiceField(label="Concepto", queryset=Concept.objects.none(), required=False)
    method = forms.ChoiceField(
        label="Medio de pago", choices=[("", "—"), *Movement.Method.choices], required=False
    )
    reference = forms.CharField(label="Referencia o ticket", max_length=100, required=False)
    description = forms.CharField(label="Observaciones", max_length=300, required=False)
    counter_account_code = forms.CharField(
        label="Contrapartida contable (código)",
        max_length=20,
        required=False,
        help_text="Opcional. Con contabilidad encendida y cuenta contable en la cuenta, genera el asiento.",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["account"].queryset = TreasuryAccount.objects.filter(is_active=True)
        self.fields["concept"].queryset = Concept.objects.filter(is_active=True, code__isnull=True)
        self.fields["date"].initial = timezone.localdate()


class TransferForm(forms.Form):
    from_account = forms.ModelChoiceField(label="Cuenta de origen", queryset=TreasuryAccount.objects.none())
    to_account = forms.ModelChoiceField(label="Cuenta de destino", queryset=TreasuryAccount.objects.none())
    date = forms.DateField(label="Fecha", widget=_date_widget())
    amount = forms.DecimalField(label="Importe", max_digits=14, decimal_places=2, min_value=0)
    description = forms.CharField(label="Observaciones", max_length=300, required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        active = TreasuryAccount.objects.filter(is_active=True)
        self.fields["from_account"].queryset = active
        self.fields["to_account"].queryset = active
        self.fields["date"].initial = timezone.localdate()


class ReasonForm(forms.Form):
    reason = forms.CharField(label="Motivo", max_length=300, widget=forms.Textarea(attrs={"rows": 2}))


class StatementUploadForm(forms.Form):
    account = forms.ModelChoiceField(label="Cuenta", queryset=TreasuryAccount.objects.none())
    file = forms.FileField(label="Archivo CSV del extracto", required=False)
    csv_text = forms.CharField(widget=forms.HiddenInput, required=False)
    file_name = forms.CharField(widget=forms.HiddenInput, required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["account"].queryset = TreasuryAccount.objects.filter(is_active=True).exclude(
            kind=TreasuryAccount.Kind.CASH
        )
