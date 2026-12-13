from decimal import Decimal

from django import forms
from django.utils import timezone

from .models import Concept, Movement, TreasuryAccount


def _date_widget():
    return forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")


def _date_field():
    return forms.DateField(
        label="Fecha",
        widget=_date_widget(),
        error_messages={"required": "Ingresá la fecha.", "invalid": "Ingresá una fecha válida (dd/mm/aaaa)."},
    )


def _amount_field(**kwargs):
    """Importe positivo con mensajes en castellano; el tipo (ingreso/egreso) define si suma o resta."""
    return forms.DecimalField(
        label="Importe",
        max_digits=14,
        decimal_places=2,
        min_value=Decimal("0.01"),
        error_messages={
            "required": "Ingresá el importe.",
            "invalid": "Ingresá un importe válido, por ejemplo 1500,50.",
            "min_value": "El importe tiene que ser mayor a 0.",
            "max_digits": "El importe es demasiado grande.",
            "max_decimal_places": "El importe admite hasta dos decimales.",
            "max_whole_digits": "El importe es demasiado grande.",
        },
        **kwargs,
    )


class AccountForm(forms.ModelForm):
    class Meta:
        model = TreasuryAccount
        fields = [
            "kind", "name", "bank_name", "account_number", "opening_balance", "opening_date",
            "ledger_account_code", "notes", "is_active",
        ]  # fmt: skip
        widgets = {"opening_date": _date_widget(), "notes": forms.Textarea(attrs={"rows": 2})}
        error_messages = {"name": {"unique": "Ya hay una cuenta con ese nombre. Usá otro."}}
        help_texts = {
            "kind": "Caja es el efectivo del local; Banco, una cuenta bancaria; Billetera, Mercado Pago o Pago Nube.",
            "opening_balance": "Lo que había en la cuenta en la fecha de abajo. Después el saldo se calcula solo.",
            "is_active": "Una cuenta inactiva no recibe movimientos nuevos, pero su historial queda.",
        }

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
        widgets = {"name": forms.TextInput(attrs={"class": "ui-input", "maxlength": 100})}
        error_messages = {
            "name": {
                "required": "Escribí el nombre del concepto.",
                "unique": "Ya hay un concepto con ese nombre.",
            }
        }


class MovementForm(forms.Form):
    account = forms.ModelChoiceField(
        label="Cuenta",
        queryset=TreasuryAccount.objects.none(),
        empty_label="Elegí una cuenta",
        error_messages={"required": "Elegí la cuenta."},
    )
    date = _date_field()
    direction = forms.ChoiceField(label="Tipo", choices=Movement.Direction.choices)
    amount = _amount_field(
        help_text="Siempre en positivo: el tipo (ingreso o egreso) define si suma o resta."
    )
    concept = forms.ModelChoiceField(
        label="Concepto", queryset=Concept.objects.none(), required=False, empty_label="Sin concepto"
    )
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
    from_account = forms.ModelChoiceField(
        label="Cuenta de origen",
        queryset=TreasuryAccount.objects.none(),
        empty_label="Elegí la cuenta de la que sale",
        error_messages={"required": "Elegí la cuenta de origen."},
    )
    to_account = forms.ModelChoiceField(
        label="Cuenta de destino",
        queryset=TreasuryAccount.objects.none(),
        empty_label="Elegí la cuenta que recibe",
        error_messages={"required": "Elegí la cuenta de destino."},
    )
    date = _date_field()
    amount = _amount_field()
    description = forms.CharField(label="Observaciones", max_length=300, required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        active = TreasuryAccount.objects.filter(is_active=True)
        self.fields["from_account"].queryset = active
        self.fields["to_account"].queryset = active
        self.fields["date"].initial = timezone.localdate()

    def clean(self):
        data = super().clean()
        origin, target = data.get("from_account"), data.get("to_account")
        if origin and target and origin == target:
            self.add_error("to_account", "La cuenta de origen no puede ser igual a la de destino.")
        return data


class ReasonForm(forms.Form):
    reason = forms.CharField(
        label="Motivo",
        max_length=300,
        widget=forms.Textarea(attrs={"rows": 2}),
        help_text="Contá por qué se revierte. Queda en la auditoría.",
        error_messages={"required": "Escribí el motivo de la reversión."},
    )


class StatementUploadForm(forms.Form):
    account = forms.ModelChoiceField(
        label="Cuenta", queryset=TreasuryAccount.objects.none(), empty_label="Elegí un banco o billetera"
    )
    file = forms.FileField(
        label="Archivo CSV del extracto",
        required=False,
        widget=forms.ClearableFileInput(attrs={"accept": ".csv,text/csv"}),
    )
    csv_text = forms.CharField(widget=forms.HiddenInput, required=False)
    file_name = forms.CharField(widget=forms.HiddenInput, required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["account"].queryset = TreasuryAccount.objects.filter(is_active=True).exclude(
            kind=TreasuryAccount.Kind.CASH
        )
