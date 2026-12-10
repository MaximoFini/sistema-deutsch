"""RC-01 (DDEV-99): datos de la empresa, reglas por usuario y verificación en dos pasos."""

import re
from datetime import timedelta
from decimal import Decimal

import pytest
from django.core import mail
from django.core.exceptions import PermissionDenied
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone

from apps.accounts import twofactor
from apps.accounts.models import TwoFactorLock
from apps.accounts.roles import ADMIN, DEPOSITO, VENTAS
from apps.audit.models import AuditLog
from apps.catalog.models import Product, Variant
from apps.core.company import cuit_is_valid, get_company, round_total
from apps.core.models import CompanySettings
from apps.customers.models import Customer
from apps.inventory import services as inventory
from apps.pricing import services as pricing
from apps.pricing.models import PriceList
from apps.sales import manual

pytestmark = pytest.mark.django_db

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 100


def company_data(**over):
    data = {
        "legal_name": "Schwimenn SAS", "trade_name": "Deutsch", "cuit": "30-71234567-1",
        "vat_condition": "RI", "personeria": "J", "default_due_days": 0, "price_decimals": 2,
        "stock_decimals": 0, "rounding": "none",
    }  # fmt: skip
    data.update(over)
    return data


# ── Empresa ──────────────────────────────────────────────────────────────


def test_cuit_check_digit():
    assert cuit_is_valid("30-71234567-1") and not cuit_is_valid("30-71234567-6")
    assert cuit_is_valid("20123456786") and not cuit_is_valid("20123456785") and not cuit_is_valid("123")


def test_company_rejects_bad_cuit(admin_client):
    r = admin_client.post(reverse("core:company"), company_data(cuit="20-12345678-5"))
    assert r.status_code == 200 and "dígito verificador" in r.content.decode()
    assert get_company().cuit == ""


def test_company_saves_and_audits(admin_client):
    r = admin_client.post(reverse("core:company"), company_data(cuit="20-12345678-6"))
    assert r.status_code == 302
    company = get_company()
    assert company.cuit == "20123456786" and company.legal_name == "Schwimenn SAS"
    assert AuditLog.objects.filter(action="company.updated").exists()


@pytest.mark.parametrize(
    "name,content",
    [("logo.png", PNG + b"0" * 210_000), ("logo.pdf", b"%PDF-1.4"), ("logo.png", b"no soy una imagen")],
)
def test_logo_rejected(admin_client, settings, tmp_path, name, content):
    settings.MEDIA_ROOT = tmp_path
    r = admin_client.post(
        reverse("core:company"), {**company_data(), "logo": SimpleUploadedFile(name, content)}
    )
    assert r.status_code == 200 and not get_company().logo


def test_logo_accepted(admin_client, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    r = admin_client.post(
        reverse("core:company"), {**company_data(), "logo": SimpleUploadedFile("logo.png", PNG)}
    )
    assert r.status_code == 302 and get_company().logo


def test_changing_vat_condition_needs_confirmation_and_is_audited(admin_client):
    admin_client.post(reverse("core:company"), company_data())
    blocked = admin_client.post(reverse("core:company"), company_data(vat_condition="MT"))
    assert blocked.status_code == 200 and get_company().vat_condition == "RI"
    ok = admin_client.post(reverse("core:company"), company_data(vat_condition="MT", confirm_vat_change="on"))
    assert ok.status_code == 302 and get_company().vat_condition == "MT"
    log = AuditLog.objects.get(action="company.vat_condition_changed")
    assert log.before == {"vat_condition": "RI"} and log.after == {"vat_condition": "MT"}


def test_company_screen_is_admin_only(client, users_by_role):
    for role in (DEPOSITO, VENTAS):
        client.force_login(users_by_role[role])
        assert client.get(reverse("core:company")).status_code == 403
    client.force_login(users_by_role[ADMIN])
    assert client.get(reverse("core:company")).status_code == 200


def test_rounding_helper():
    company = CompanySettings(rounding="100")
    assert round_total(Decimal("1234.56"), company) == Decimal("1235")
    assert round_total(Decimal("1234.567"), CompanySettings(rounding="none")) == Decimal("1234.57")


# ── Usuarios: descuento máximo ───────────────────────────────────────────


@pytest.fixture
def variant():
    v = Variant.objects.create(product=Product.objects.create(name="Buzo"), sku="BUZ-1")
    inventory.apply_sync_level(v, inventory.default_warehouse(), 5)
    pricing.set_price(PriceList.objects.get(code="MINORISTA"), v, Decimal("1000"))
    return v


def test_discount_above_user_limit_rejected(users_by_role, variant):
    seller = users_by_role[VENTAS]
    seller.max_discount_pct = Decimal("10")
    seller.save()
    customer = Customer.objects.create(legal_name="Juan")
    with pytest.raises(manual.ManualOrderError, match="descuento"):
        manual.create_manual_order(
            customer=customer, delivery="pickup", user=seller,
            lines=[manual.ManualLine(variant, Decimal(1), unit_price=Decimal("850"))],
        )  # fmt: skip
    doc = manual.create_manual_order(
        customer=customer, delivery="pickup", user=seller,
        lines=[manual.ManualLine(variant, Decimal(1), unit_price=Decimal("900"))],
    )  # fmt: skip
    assert doc.total == Decimal("900.00")


def test_no_limit_means_any_price(users_by_role, variant):
    doc = manual.create_manual_order(
        customer=Customer.objects.create(legal_name="Ana"), delivery="pickup", user=users_by_role[ADMIN],
        lines=[manual.ManualLine(variant, Decimal(1), unit_price=Decimal("100"))],
    )  # fmt: skip
    assert doc.total == Decimal("100.00")


# ── Usuarios: edición de las reglas ──────────────────────────────────────


def test_user_form_saves_rules(admin_client, make_user):
    target = make_user("vende@test.local", VENTAS)
    wh = inventory.default_warehouse()
    r = admin_client.post(
        reverse("accounts:user_edit", args=[target.pk]),
        {
            "full_name": target.full_name, "email": target.email, "role": target.groups.first().pk,
            "commission_pct": "3.5", "max_discount_pct": "12", "restricted_warehouses": [wh.pk],
            "two_factor_enabled": "on",
        },
    )  # fmt: skip
    assert r.status_code == 302
    target.refresh_from_db()
    assert target.commission_pct == Decimal("3.50") and target.max_discount_pct == Decimal("12")
    assert target.two_factor_enabled and list(target.restricted_warehouses.all()) == [wh]
    assert AuditLog.objects.filter(action="user.two_factor_changed").exists()


# ── Verificación en dos pasos ────────────────────────────────────────────


@pytest.fixture
def user_2fa(make_user):
    user = make_user("dos@test.local", ADMIN)
    user.two_factor_enabled = True
    user.save()
    return user


def login(client, user, password="clave-de-test-123"):
    return client.post(reverse("accounts:login"), {"username": user.email, "password": password})


def sent_code():
    return re.search(r"es (\d{6})", mail.outbox[-1].body).group(1)


def test_login_asks_for_code_and_then_enters(client, user_2fa):
    r = login(client, user_2fa)
    assert r.status_code == 302 and r.url == reverse("accounts:two_factor")
    assert "_auth_user_id" not in client.session and len(mail.outbox) == 1
    ok = client.post(reverse("accounts:two_factor"), {"code": sent_code()})
    assert ok.status_code == 302 and client.session["_auth_user_id"] == str(user_2fa.pk)


def test_wrong_code_does_not_enter(client, user_2fa):
    login(client, user_2fa)
    r = client.post(reverse("accounts:two_factor"), {"code": "000000"})
    assert r.status_code == 200 and "_auth_user_id" not in client.session


def test_lock_after_five_failures_for_five_minutes(client, user_2fa):
    login(client, user_2fa)
    real = sent_code()
    for _ in range(5):
        client.post(reverse("accounts:two_factor"), {"code": "000000"})
    locked = client.post(reverse("accounts:two_factor"), {"code": real})
    assert "_auth_user_id" not in client.session and "Demasiados intentos" in locked.content.decode()
    lock = TwoFactorLock.objects.get(user=user_2fa)
    assert timedelta(minutes=4) < lock.locked_until - timezone.now() <= timedelta(minutes=5)
    with pytest.raises(twofactor.Locked):
        twofactor.send_code(user_2fa)
    lock.locked_until = timezone.now() - timedelta(seconds=1)
    lock.save()
    twofactor.send_code(user_2fa)
    assert client.post(reverse("accounts:two_factor"), {"code": sent_code()}).status_code == 302


def test_code_is_single_use(client, user_2fa):
    login(client, user_2fa)
    code = sent_code()
    assert twofactor.verify_code(user_2fa, code) is True
    assert twofactor.verify_code(user_2fa, code) is False


def test_without_2fa_login_is_unchanged(client, admin_user):
    assert login(client, admin_user).url == reverse("core:home") and not mail.outbox


def test_two_factor_page_without_login_redirects(client):
    assert client.get(reverse("accounts:two_factor")).status_code == 302


# ── Depósitos permitidos ─────────────────────────────────────────────────


def test_warehouse_restriction_raises_403(users_by_role):
    user = users_by_role[DEPOSITO]
    default = inventory.default_warehouse()
    other = inventory.Warehouse.objects.create(code="OTRO", name="Otro depósito")
    user.restricted_warehouses.add(default)
    inventory.assert_can_use_warehouse(user, default)
    with pytest.raises(PermissionDenied):
        inventory.assert_can_use_warehouse(user, other)
    unrestricted = users_by_role[ADMIN]
    inventory.assert_can_use_warehouse(unrestricted, other)
