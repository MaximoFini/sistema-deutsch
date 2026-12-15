"""Crea (o reutiliza) un super administrador de KEI Software y muestra su enlace para elegir contraseña.

    python manage.py crear_superadmin_kei --email persona@kei.example --nombre "Nombre Apellido"

No pide ni muestra contraseñas: la persona la elige con el enlace de un solo uso.
"""

from django.contrib.auth.tokens import default_token_generator
from django.core.management.base import BaseCommand, CommandError
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from apps.accounts.models import User


class Command(BaseCommand):
    help = "Crea un super administrador de KEI Software (sin contraseña) y muestra el enlace para elegirla."

    def add_arguments(self, parser):
        parser.add_argument("--email", required=True)
        parser.add_argument("--nombre", required=True)
        parser.add_argument(
            "--base-url", default="", help="Dirección pública del sistema, p. ej. https://panel.ejemplo.com"
        )

    def handle(self, *args, email, nombre, base_url, **options):
        email = email.strip().lower()
        if "@" not in email:
            raise CommandError("El email no es válido.")
        user = User.objects.filter(email__iexact=email).first()
        if user is None:
            user = User.objects.create_user(
                email=email, full_name=nombre.strip(), is_staff=True, is_superuser=True
            )
            self.stdout.write(self.style.SUCCESS(f"Creado: {user.email}"))
        elif not user.is_superuser:
            raise CommandError(
                "Ese email ya es de un usuario de Deutsch: no se lo convierte en super administrador por comando."
            )
        else:
            self.stdout.write(f"Ya existía: {user.email}")
        uid = urlsafe_base64_encode(force_bytes(user.pk))
        path = reverse(
            "accounts:password_reset_confirm",
            kwargs={"uidb64": uid, "token": default_token_generator.make_token(user)},
        )
        self.stdout.write(f"Enlace para elegir la contraseña (un solo uso): {base_url.rstrip('/')}{path}")
