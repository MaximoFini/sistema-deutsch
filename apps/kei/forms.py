from django import forms
from django.contrib.auth.models import Group

from apps.accounts.models import User
from apps.accounts.roles import ROLE_NAMES

KEI_ROLE = "kei"


class PlatformUserForm(forms.Form):
    full_name = forms.CharField(label="Nombre completo", max_length=150)
    email = forms.EmailField(label="Email")
    role = forms.ChoiceField(label="Rol", choices=[])
    two_factor_enabled = forms.BooleanField(
        label="Pedir código por email al ingresar", required=False, initial=True
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        roles = list(Group.objects.filter(name__in=ROLE_NAMES).order_by("name").values_list("pk", "name"))
        self.fields["role"].choices = (
            [("", "Elegir…")]
            + [(str(pk), name) for pk, name in roles]
            + [(KEI_ROLE, "Super administrador KEI (equipo de la empresa de software)")]
        )

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("Ya hay un usuario con ese email.")
        return email

    def clean_full_name(self):
        return " ".join(self.cleaned_data["full_name"].split())
