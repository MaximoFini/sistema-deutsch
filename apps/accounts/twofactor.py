"""Verificación en dos pasos por email (RC-01).

Al ingresar con usuario y contraseña correctos, si el usuario la tiene activa, no se abre la sesión:
se manda un código de 6 dígitos por email y recién al ingresarlo se entra. Después de 5 códigos
errados seguidos el usuario queda bloqueado 5 minutos.
"""

import secrets
from datetime import timedelta

from django.contrib.auth.hashers import check_password, make_password
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone

from .models import EmailCode, TwoFactorLock, User

SESSION_KEY = "pending_2fa"


class Locked(Exception):
    def __init__(self, until):
        self.until = until
        super().__init__("Demasiados intentos")


def lock_for(user: User):
    lock = TwoFactorLock.objects.filter(user=user).first()
    if lock and lock.locked_until and lock.locked_until > timezone.now():
        return lock.locked_until
    return None


@transaction.atomic
def send_code(user: User) -> None:
    until = lock_for(user)
    if until:
        raise Locked(until)
    EmailCode.objects.filter(user=user, used=False).update(used=True)
    code = f"{secrets.randbelow(1_000_000):06d}"
    EmailCode.objects.create(
        user=user,
        code_hash=make_password(code),
        expires_at=timezone.now() + timedelta(minutes=EmailCode.VALID_MINUTES),
    )
    send_mail(
        subject="Tu código para ingresar al Sistema Deutsch",
        message=(
            f"Tu código es {code}.\n\nVale {EmailCode.VALID_MINUTES} minutos. "
            "Si no intentaste ingresar, cambiá tu contraseña y avisale a un administrador."
        ),
        from_email=None,
        recipient_list=[user.email],
    )


@transaction.atomic
def verify_code(user: User, code: str) -> bool:
    """True si el código es el vigente. Cuenta los errores y bloquea al llegar al máximo."""
    until = lock_for(user)
    if until:
        raise Locked(until)
    lock, _ = TwoFactorLock.objects.select_for_update().get_or_create(user=user)
    entry = EmailCode.objects.filter(user=user, used=False, expires_at__gt=timezone.now()).first()
    if entry and check_password((code or "").strip(), entry.code_hash):
        entry.used = True
        entry.save(update_fields=["used"])
        lock.failures = 0
        lock.locked_until = None
        lock.save(update_fields=["failures", "locked_until"])
        return True
    lock.failures += 1
    if lock.failures >= EmailCode.MAX_ATTEMPTS:
        lock.locked_until = timezone.now() + timedelta(minutes=EmailCode.LOCK_MINUTES)
        lock.failures = 0
        EmailCode.objects.filter(user=user, used=False).update(used=True)
    lock.save(update_fields=["failures", "locked_until"])
    return False
