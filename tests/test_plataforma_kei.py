"""Super administrador de KEI Software: panel de plataforma, alta de usuarios y aislamiento de Deutsch."""

import pytest
from django.urls import reverse

from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.core.navigation import Navigation

pytestmark = pytest.mark.django_db


@pytest.fixture
def kei_user(db):
    return User.objects.create_user(
        email="kei@kei.test",
        password="Clave-segura-12345",
        full_name="Equipo KEI",
        is_staff=True,
        is_superuser=True,
    )


@pytest.fixture
def kei_client(kei_user):
    from django.test import Client

    c = Client()
    c.force_login(kei_user)
    return c


@pytest.mark.parametrize("name", ["kei:dashboard", "kei:users", "kei:user_create"])
def test_only_kei_sees_platform(admin_client, kei_client, name):
    assert admin_client.get(reverse(name)).status_code == 403  # el Administrador de Deutsch no entra
    assert kei_client.get(reverse(name)).status_code == 200


def test_dashboard_renders_without_crashing(kei_client):
    html = kei_client.get(reverse("kei:dashboard")).content.decode()
    assert "Plataforma KEI" in html and "Rendimiento" in html


def test_navigation_group_only_for_kei(admin_user, kei_user):
    assert "kei" not in [g.group.key for g in Navigation(admin_user, "/").groups]
    assert "kei" in [g.group.key for g in Navigation(kei_user, "/").groups]


def test_create_role_user_gives_one_time_link_and_no_password(kei_client, roles):
    from django.contrib.auth.models import Group

    role = Group.objects.get(name="Ventas")
    resp = kei_client.post(
        reverse("kei:user_create"), {"full_name": "Ana Ventas", "email": "ana@deutsch.test", "role": role.pk}
    )
    assert resp.status_code == 200
    body = resp.content.decode()
    assert "/cuenta/recuperar/" in body and "Clave" not in body
    user = User.objects.get(email="ana@deutsch.test")
    assert not user.has_usable_password() and not user.is_superuser
    assert AuditLog.objects.filter(action="platform.access_link_generated").exists()


def test_create_kei_superadmin(kei_client):
    resp = kei_client.post(
        reverse("kei:user_create"), {"full_name": "Otro KEI", "email": "otro@kei.test", "role": "kei"}
    )
    assert resp.status_code == 200
    user = User.objects.get(email="otro@kei.test")
    assert user.is_superuser and user.is_staff and not user.has_usable_password()


def test_duplicate_email_rejected(kei_client, admin_user):
    resp = kei_client.post(
        reverse("kei:user_create"), {"full_name": "Dup", "email": admin_user.email.upper(), "role": "kei"}
    )
    assert resp.status_code == 200 and User.objects.filter(email__iexact=admin_user.email).count() == 1


def test_deutsch_admin_cannot_see_or_edit_kei_users(admin_client, kei_user):
    assert kei_user.email not in admin_client.get(reverse("accounts:user_list")).content.decode()
    assert admin_client.get(reverse("accounts:user_edit", args=[kei_user.pk])).status_code == 404
    assert admin_client.post(reverse("accounts:user_toggle_active", args=[kei_user.pk])).status_code == 404
    kei_user.refresh_from_db()
    assert kei_user.is_active


def test_cannot_deactivate_last_superadmin_or_self(kei_client, kei_user):
    kei_client.post(reverse("kei:user_toggle", args=[kei_user.pk]))
    kei_user.refresh_from_db()
    assert kei_user.is_active


def test_email_failure_does_not_break_user_creation(kei_client, roles, settings):
    settings.EMAIL_BACKEND = "tests.test_plataforma_kei.BrokenBackend"
    from django.contrib.auth.models import Group

    role = Group.objects.get(name="Depósito")
    resp = kei_client.post(
        reverse("kei:user_create"), {"full_name": "Sin Mail", "email": "sin@mail.test", "role": role.pk}
    )
    assert resp.status_code == 200 and User.objects.filter(email="sin@mail.test").exists()


from django.core.mail.backends.base import BaseEmailBackend  # noqa: E402


class BrokenBackend(BaseEmailBackend):
    def send_messages(self, email_messages):
        raise ConnectionError("SMTP caído")


def test_admin_login_goes_through_panel_login(client):
    resp = client.get("/soporte/login/?next=/soporte/")
    assert resp.status_code == 302 and resp["Location"].startswith("/cuenta/login/")


def test_two_factor_resend_has_cooldown(client, make_user, settings):
    from django.core import mail

    user = make_user("dos@test.local", "Ventas")
    user.two_factor_enabled = True
    user.set_password("clave-de-test-123")
    user.save()
    client.post("/cuenta/login/", {"username": user.email, "password": "clave-de-test-123"})
    sent = len(mail.outbox)
    client.post("/cuenta/verificacion/", {"resend": "1"})
    client.post("/cuenta/verificacion/", {"resend": "1"})
    assert len(mail.outbox) == sent + 1  # el segundo pedido seguido no manda otro código


def test_password_reset_limited_per_email(client, make_user):
    from django.core import mail

    make_user("rec@test.local", "Ventas")
    for _ in range(8):
        client.post("/cuenta/recuperar/", {"email": "rec@test.local"})
    assert len(mail.outbox) <= 5
