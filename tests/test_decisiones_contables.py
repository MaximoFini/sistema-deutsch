# ruff: noqa: F811
"""Decisiones del dueño (2026-12-15): anular una compra revierte el costo promedio, y la fecha de cierre contable
frena a todos menos al Administrador (que puede saltearla y queda en auditoría)."""

from datetime import timedelta
from decimal import Decimal as D

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.accounting import services as accounting
from apps.accounting.models import Account, JournalEntry
from apps.accounts.roles import DEPOSITO
from apps.alerts.models import Alert
from apps.audit.models import AuditLog
from apps.inventory import services as inventory
from apps.inventory.models import StockMovement
from apps.pricing import services as pricing
from apps.pricing.models import VariantCost
from apps.purchasing import services
from apps.purchasing.services import PurchaseError
from apps.treasury import services as treasury
from apps.treasury.models import Movement, TreasuryAccount
from apps.treasury.services import TreasuryError
from tests.test_compras_rc09 import buy, line, owned, supplier, variant, wh  # noqa: F401

pytestmark = pytest.mark.django_db

TODAY = timezone.localdate


def days_ago(n):
    return TODAY() - timedelta(days=n)


def cost(v):
    return pricing.current_cost(v).cost


def seed_stock(variant, wh, qty, unit_cost):
    """Stock inicial con su costo (como si viniera de antes)."""
    pricing.set_cost(variant, unit_cost)
    inventory.move_on_hand(variant, wh, qty, kind=StockMovement.Kind.ADJUSTMENT)


# ═══ 1 · Anular una compra revierte el costo promedio ═══════════════════════


def test_anular_recalcula_el_costo_sin_esa_compra(owned, supplier, wh, variant, admin_user):
    seed_stock(variant, wh, 10, 500)
    a = buy(supplier, admin_user, number="0001-00000001", warehouse=wh, lines=[line(variant, 10, 1000)])
    assert cost(variant) == D("750.00")
    buy(supplier, admin_user, number="0001-00000002", warehouse=wh, lines=[line(variant, 10, 2000)])
    assert cost(variant) == D("1166.67")  # (20 × 750 + 10 × 2000) / 30
    services.void_purchase(a, reason="Se cargó mal", user=admin_user)
    assert cost(variant) == D("1250.00")  # (10 × 500 + 10 × 2000) / 20, como si A nunca hubiera entrado
    last = VariantCost.objects.filter(variant=variant).order_by("-valid_from", "-id").first()
    assert last.source == VariantCost.Source.PURCHASE and "Anulación" in last.note
    assert VariantCost.objects.filter(variant=variant).count() == 4  # el historial no se pisa


def test_anular_la_unica_compra_vuelve_al_costo_anterior(owned, supplier, wh, variant, admin_user):
    seed_stock(variant, wh, 10, 500)
    p = buy(supplier, admin_user, warehouse=wh, lines=[line(variant, 10, 1000)])
    assert cost(variant) == D("750.00")
    services.void_purchase(p, reason="Error", user=admin_user)
    assert cost(variant) == D("500.00")


def test_anular_con_ventas_posteriores_avisa_y_no_toca_lo_vendido(owned, supplier, wh, variant, admin_user):
    seed_stock(variant, wh, 10, 500)
    p = buy(supplier, admin_user, warehouse=wh, lines=[line(variant, 10, 1000)])
    inventory.move_on_hand(variant, wh, -4, kind=StockMovement.Kind.SALE)
    sale = StockMovement.objects.get(kind="sale")
    notices = services.void_purchase(p, reason="Duplicada", user=admin_user)
    assert any("salida" in n and "con el costo de esa compra" in n for n in notices)
    assert Alert.objects.filter(
        alert_type__code="purchasing.void_with_sales", title__contains=variant.sku
    ).exists()
    log = AuditLog.objects.filter(action="purchasing.cost_recalculated").get()
    assert log.after["salidas_posteriores"] == 1
    sale.refresh_from_db()
    assert sale.quantity == -4  # la venta pasada queda como estaba
    assert cost(variant) == D("500.00")


def test_anular_con_lo_recibido_ya_consumido_es_seguro(owned, supplier, wh, variant, admin_user):
    """Stock en cero y todo lo de la compra vendido: sin la compra el stock quedaría negativo. Se parte de
    cero, el costo vuelve al anterior (nunca negativo ni raro) y se avisa de la venta."""
    pricing.set_cost(variant, 500)
    p = buy(supplier, admin_user, warehouse=wh, lines=[line(variant, 10, 1000)])
    inventory.move_on_hand(variant, wh, -10, kind=StockMovement.Kind.SALE)
    notices = services.void_purchase(p, reason="Error", user=admin_user)
    assert cost(variant) == D("500.00") and cost(variant) >= 0
    assert any("salida" in n for n in notices)


def test_anular_sin_costo_anterior_deja_el_costo_y_avisa(owned, supplier, wh, variant, admin_user):
    p = buy(supplier, admin_user, warehouse=wh, lines=[line(variant, 10, 1000)])
    inventory.move_on_hand(variant, wh, -10, kind=StockMovement.Kind.SALE)
    notices = services.void_purchase(p, reason="Error", user=admin_user)
    assert cost(variant) == D("1000.00")  # no hay un costo conocido al que volver: no se inventa uno
    assert any("no había un costo anterior" in n for n in notices)


def test_si_el_costo_se_cargo_a_mano_despues_no_se_pisa(owned, supplier, wh, variant, admin_user):
    seed_stock(variant, wh, 10, 500)
    p = buy(supplier, admin_user, warehouse=wh, lines=[line(variant, 10, 1000)])
    pricing.set_cost(variant, 900, source=VariantCost.Source.MANUAL, user=admin_user)
    notices = services.void_purchase(p, reason="Error", user=admin_user)
    assert cost(variant) == D("900.00")
    assert any("a mano" in n for n in notices)


def test_anular_reprecia_por_la_forma_existente(owned, supplier, wh, variant, admin_user):
    from apps.core import sources
    from apps.core.models import DataSource

    sources.set_source("price", DataSource.Source.SYSTEM)
    seed_stock(variant, wh, 10, 500)
    p = buy(supplier, admin_user, warehouse=wh, lines=[line(variant, 10, 1000)])
    pricing.save_pricing(variant, margin_pct=D(100), vat_rate=D(21), user=admin_user)
    base = pricing.base_list()
    assert base is not None
    pricing.reprice_from_cost(variant, user=admin_user)
    before = pricing.current_price(base, variant).price
    services.void_purchase(p, reason="Error", user=admin_user)
    assert (
        pricing.current_price(base, variant).price < before
    )  # el precio sigue al costo (sin escribir a canales)


def test_anular_una_nota_de_credito_no_toca_el_costo(owned, supplier, wh, variant, admin_user):
    seed_stock(variant, wh, 10, 500)
    nc = buy(supplier, admin_user, doc_type="NCA", warehouse=wh, lines=[line(variant, 2, 1000)])
    services.void_purchase(nc, reason="Error", user=admin_user)
    assert cost(variant) == D("500.00")


def test_anular_con_contabilium_dueno_del_stock_vuelve_a_la_ultima_compra_vigente(
    supplier, wh, variant, admin_user
):
    pricing.set_cost(variant, 500)
    a = buy(supplier, admin_user, number="0001-00000001", warehouse=wh, lines=[line(variant, 10, 1000)])
    buy(supplier, admin_user, number="0001-00000002", warehouse=wh, lines=[line(variant, 10, 1800)])
    services.void_purchase(a, reason="Error", user=admin_user)
    assert cost(variant) == D("1800.00")  # sin stock propio el costo es el de la última compra vigente


# ═══ 2 · Fecha de cierre contable ═══════════════════════════════════════════


@pytest.fixture
def cerrado(settings):
    settings.ACCOUNTING_ENABLED = True
    cfg = accounting.get_settings()
    cfg.restriction_date = days_ago(10)
    cfg.save()
    return cfg.restriction_date


@pytest.fixture
def deposito(make_user):
    return make_user("deposito@test.local", DEPOSITO)


def manual(on, user, **kw):
    return accounting.create_manual_entry(
        on_date=on, description="Prueba",
        lines=[(Account.objects.get(code="1.1.01.01"), D(100), D(0), None),
               (Account.objects.get(code="4.1.02"), D(0), D(100), None)],
        user=user, **kw,
    )  # fmt: skip


def msg(limit):
    return f"El período está cerrado hasta {limit:%d/%m/%Y}. Pedile a un administrador."


def test_no_administrador_no_carga_asiento_manual_en_periodo_cerrado(cerrado, deposito):
    with pytest.raises(accounting.PeriodClosed) as exc:
        manual(cerrado, deposito)  # igual a la fecha de cierre también está cerrado
    assert str(exc.value) == msg(cerrado)
    assert not JournalEntry.objects.exists()
    manual(cerrado + timedelta(days=1), deposito)  # un día después sí


def test_administrador_saltea_el_cierre_y_queda_en_auditoria(cerrado, admin_user):
    entry = manual(days_ago(30), admin_user)
    assert entry.pk
    log = AuditLog.objects.get(action="accounting.closed_period_override")
    assert log.actor == admin_user and log.after["operacion"] == "asiento manual"
    assert log.after["cierre"] == f"{cerrado:%d/%m/%Y}"


def test_superusuario_tambien_pasa(cerrado, make_user):
    su = make_user("su@test.local")
    su.is_superuser = True
    su.save()
    manual(days_ago(30), su)
    assert AuditLog.objects.filter(action="accounting.closed_period_override").count() == 1


def test_sin_fecha_de_cierre_no_hay_limite_ni_auditoria(settings, deposito):
    settings.ACCOUNTING_ENABLED = True
    manual(days_ago(400), deposito)
    assert not AuditLog.objects.filter(action="accounting.closed_period_override").exists()


def test_borrar_asiento_manual_cerrado_solo_administrador(cerrado, deposito, admin_user, settings):
    entry = manual(cerrado + timedelta(days=1), admin_user)
    cfg = accounting.get_settings()
    cfg.restriction_date = entry.date  # ahora el asiento quedó dentro del período cerrado
    cfg.save()
    with pytest.raises(accounting.PeriodClosed, match="Pedile a un administrador"):
        accounting.delete_manual_entry(entry, user=deposito)
    assert JournalEntry.objects.filter(pk=entry.pk).exists()
    accounting.delete_manual_entry(entry, user=admin_user)
    assert not JournalEntry.objects.filter(pk=entry.pk).exists()
    assert AuditLog.objects.filter(action="accounting.closed_period_override").exists()


def test_contraasiento_en_periodo_cerrado_solo_administrador(cerrado, deposito, admin_user):
    event = accounting.AccountingEvent(
        event_type="cash_income", source_key="t:1", occurred_on=cerrado + timedelta(days=1), description="x",
        components={"amount": D(100)}, account_overrides={"caja": "1.1.01.01", "cuenta_elegida": "4.1.02"},
    )  # fmt: skip
    assert accounting.post_event(event) is not None
    cfg = accounting.get_settings()
    cfg.restriction_date = TODAY()  # el asiento original queda cerrado, y el contraasiento de hoy también
    cfg.save()
    with pytest.raises(accounting.PeriodClosed):
        accounting.reverse_event("t:1", "Error", TODAY(), user=deposito)
    assert accounting.reverse_event("t:1", "Error", TODAY(), user=admin_user).reverses is not None
    assert AuditLog.objects.filter(action="accounting.closed_period_override").exists()


def test_lo_automatico_sigue_frenado_por_el_motor_y_queda_pendiente(cerrado, admin_user):
    event = accounting.AccountingEvent(
        event_type="cash_income", source_key="t:2", occurred_on=days_ago(30), description="x",
        components={"amount": D(100)}, account_overrides={"caja": "1.1.01.01", "cuenta_elegida": "4.1.02"},
    )  # fmt: skip
    assert accounting.post_event(event, user=admin_user) is None  # sin pedido expreso no se saltea
    assert not JournalEntry.objects.exists()


def test_pantalla_de_borrado_muestra_el_mensaje_claro(cerrado, client, deposito, admin_user):
    from django.contrib.auth.models import Permission

    entry = manual(cerrado + timedelta(days=1), admin_user)
    cfg = accounting.get_settings()
    cfg.restriction_date = entry.date
    cfg.save()
    deposito.user_permissions.add(Permission.objects.get(codename="delete_manual_entry"))
    client.force_login(deposito)
    resp = client.post(reverse("accounting:manual_entry_delete", args=[entry.pk]), follow=True)
    assert msg(entry.date) in [str(m) for m in resp.context["messages"]]
    assert JournalEntry.objects.filter(pk=entry.pk).exists()


# ── Tesorería ──


@pytest.fixture
def caja():
    acc = TreasuryAccount.objects.create(
        name="Caja del local", kind="cash", opening_date=days_ago(90), ledger_account_code="1.1.01.01"
    )
    return acc


@pytest.fixture
def banco():
    return TreasuryAccount.objects.create(
        name="Banco", kind="bank", opening_date=days_ago(90), ledger_account_code="1.1.01.03"
    )


def add(caja, user, on, **kw):
    return treasury.record_movement(
        caja, date=on, direction=Movement.Direction.IN, amount=D(100), user=user,
        counter_account_code="4.1.02", **kw,
    )  # fmt: skip


def test_tesoreria_no_administrador_no_carga_con_fecha_cerrada(cerrado, caja, deposito):
    with pytest.raises(TreasuryError) as exc:
        add(caja, deposito, days_ago(30))
    assert str(exc.value) == msg(cerrado)
    assert not Movement.objects.exists() and not JournalEntry.objects.exists()
    add(caja, deposito, TODAY())


def test_tesoreria_administrador_carga_con_fecha_cerrada_genera_asiento_y_audita(cerrado, caja, admin_user):
    m = add(caja, admin_user, days_ago(30))
    assert JournalEntry.objects.filter(source_key=f"treasury:movement:{m.pk}", date=days_ago(30)).exists()
    assert AuditLog.objects.filter(action="accounting.closed_period_override").count() == 1


def test_tesoreria_sin_cuenta_contable_no_hay_asiento_y_no_se_frena(cerrado, deposito):
    plain = TreasuryAccount.objects.create(name="Caja chica", kind="cash", opening_date=days_ago(90))
    treasury.record_movement(
        plain, date=days_ago(30), direction=Movement.Direction.IN, amount=D(10), user=deposito
    )


def test_tesoreria_transferencia_en_periodo_cerrado(cerrado, caja, banco, deposito, admin_user):
    with pytest.raises(TreasuryError, match="Pedile a un administrador"):
        treasury.add_transfer(caja, banco, date=days_ago(30), amount=D(50), user=deposito)
    assert not Movement.objects.exists()
    t = treasury.add_transfer(caja, banco, date=days_ago(30), amount=D(50), user=admin_user)
    assert JournalEntry.objects.filter(source_key=f"treasury:transfer:{t.pk}").exists()


def test_tesoreria_revertir_movimiento_de_periodo_cerrado(settings, caja, deposito, admin_user):
    settings.ACCOUNTING_ENABLED = True
    m = add(caja, deposito, days_ago(30))  # todavía no hay cierre
    cfg = accounting.get_settings()
    cfg.restriction_date = days_ago(10)
    cfg.save()
    with pytest.raises(TreasuryError, match="Pedile a un administrador"):
        treasury.revert_movement(m, reason="Error", user=deposito)
    assert not Movement.objects.filter(reverses=m).exists()
    treasury.revert_movement(m, reason="Error", user=admin_user)
    assert JournalEntry.objects.get(source_key=f"treasury:movement:{m.pk}").status == "reversed"
    assert AuditLog.objects.filter(action="accounting.closed_period_override").exists()


def test_tesoreria_revertir_transferencia_de_periodo_cerrado(settings, caja, banco, deposito, admin_user):
    settings.ACCOUNTING_ENABLED = True
    t = treasury.add_transfer(caja, banco, date=days_ago(30), amount=D(50), user=deposito)
    cfg = accounting.get_settings()
    cfg.restriction_date = days_ago(10)
    cfg.save()
    with pytest.raises(TreasuryError, match="Pedile a un administrador"):
        treasury.revert_transfer(t, reason="Error", user=deposito)
    t.refresh_from_db()
    assert t.reverted_at is None
    treasury.revert_transfer(t, reason="Error", user=admin_user)
    assert JournalEntry.objects.get(source_key=f"treasury:transfer:{t.pk}").status == "reversed"


# ── Compras ──


def test_anular_compra_con_asiento_en_periodo_cerrado_solo_administrador(
    cerrado, supplier, deposito, admin_user
):
    p = buy(supplier, accounting_date=days_ago(30), taxed_21=D(1000))
    # la compra se cargó antes del cierre: el asiento se frena (cerrado) y queda pendiente, así que armamos uno
    # vigente a mano para probar la anulación
    JournalEntry.objects.create(
        date=days_ago(30), description="Compra", origin="purchase_invoice", source_key=p.source_key, version=1
    )
    with pytest.raises(PurchaseError, match="Pedile a un administrador"):
        services.void_purchase(p, reason="Error", user=deposito)
    p.refresh_from_db()
    assert not p.is_voided
    services.void_purchase(p, reason="Error", user=admin_user)
    p.refresh_from_db()
    assert p.is_voided
    assert AuditLog.objects.filter(action="accounting.closed_period_override").exists()
