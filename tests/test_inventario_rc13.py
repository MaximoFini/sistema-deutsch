"""RC-13 (DDEV-111): depósitos, ajustes, transferencias, reservas y consumo de stock."""

from decimal import Decimal

import pytest
from django.core.exceptions import PermissionDenied
from django.utils import timezone

from apps.accounts.roles import DEPOSITO
from apps.audit.models import AuditLog
from apps.catalog.models import Product, Variant
from apps.core import sources
from apps.core.models import DataSource
from apps.customers.models import Customer
from apps.integrations.models import Channel
from apps.inventory import documents, orders, services
from apps.inventory.documents import Line, StockError
from apps.inventory.models import StockAdjustment, StockLevel, StockMovement, Warehouse
from apps.sales import returns, states
from apps.sales.models import SalesDocument, SalesLine, Shipment

pytestmark = pytest.mark.django_db


@pytest.fixture
def owned():
    sources.set_source("stock", DataSource.Source.SYSTEM)


@pytest.fixture
def wh():
    return services.default_warehouse()


@pytest.fixture
def other_wh():
    return Warehouse.objects.create(code="LOCAL2", name="Local 2")


@pytest.fixture
def variant(wh):
    v = Variant.objects.create(product=Product.objects.create(name="Buzo"), sku="BUZ-1")
    services.apply_sync_level(v, wh, 20)
    return v


def level(variant, warehouse):
    return StockLevel.objects.get(variant=variant, warehouse=warehouse)


def order_doc(variant, qty=2, channel="tiendanube", method="carrier"):
    doc = SalesDocument.objects.create(
        doc_type=SalesDocument.DocType.ORDER, channel=Channel.objects.get(code=channel),
        customer=Customer.objects.create(legal_name="Cli"), status=states.NEW, issued_at=timezone.now(),
    )  # fmt: skip
    SalesLine.objects.create(
        document=doc, variant=variant, sku_snapshot=variant.sku, description_snapshot="x",
        quantity=Decimal(qty), unit_price=Decimal(100),
    )  # fmt: skip
    Shipment.objects.create(document=doc, method=method, status="pending")
    return doc


# ── Ajustes ──────────────────────────────────────────────────────────────


def test_replace_sets_stock_and_leaves_movement(owned, admin_user, wh, variant):
    doc = documents.adjust(warehouse=wh, mode="replace", lines=[Line(variant, 12)], user=admin_user)
    assert level(variant, wh).on_hand == 12
    mv = StockMovement.objects.filter(kind="adjustment").get()
    assert mv.quantity == -8 and mv.on_hand_after == 12 and mv.reference == doc
    assert AuditLog.objects.filter(action="stock.adjusted").exists()


def test_modify_adds_or_subtracts(owned, admin_user, wh, variant):
    documents.adjust(warehouse=wh, mode="modify", lines=[Line(variant, -4)], user=admin_user)
    assert level(variant, wh).on_hand == 16


def test_adjust_below_reserved_is_rejected_and_creates_nothing(owned, admin_user, wh, variant):
    services.change_reserved(variant, wh, 8)
    with pytest.raises(StockError, match="reservad"):
        documents.adjust(warehouse=wh, mode="replace", lines=[Line(variant, 5)], user=admin_user)
    assert level(variant, wh).on_hand == 20 and not StockAdjustment.objects.exists()


def test_adjust_refused_while_contabilium_owns_stock(admin_user, wh, variant):
    with pytest.raises(StockError, match="Contabilium"):
        documents.adjust(warehouse=wh, mode="modify", lines=[Line(variant, 1)], user=admin_user)


# ── Transferencias ───────────────────────────────────────────────────────


def test_transfer_moves_stock_atomically(owned, admin_user, wh, other_wh, variant):
    documents.transfer(origin=wh, destination=other_wh, lines=[Line(variant, 5)], user=admin_user)
    assert level(variant, wh).on_hand == 15 and level(variant, other_wh).on_hand == 5
    assert StockMovement.objects.filter(kind="transfer").count() == 2


def test_transfer_over_available_rejected(owned, admin_user, wh, other_wh, variant):
    services.change_reserved(variant, wh, 17)  # disponible 3
    with pytest.raises(StockError, match="disponibles"):
        documents.transfer(origin=wh, destination=other_wh, lines=[Line(variant, 5)], user=admin_user)
    assert level(variant, wh).on_hand == 20 and not StockLevel.objects.filter(warehouse=other_wh).exists()


def test_transfer_second_line_failure_rolls_back_first(owned, admin_user, wh, other_wh, variant):
    v2 = Variant.objects.create(product=variant.product, sku="BUZ-2")
    services.apply_sync_level(v2, wh, 1)
    with pytest.raises(StockError):
        documents.transfer(
            origin=wh, destination=other_wh, lines=[Line(variant, 5), Line(v2, 9)], user=admin_user
        )
    assert level(variant, wh).on_hand == 20 and not StockLevel.objects.filter(warehouse=other_wh).exists()


def test_user_restricted_to_other_warehouse_gets_403(owned, make_user, wh, other_wh, variant):
    user = make_user("dep@test.local", DEPOSITO)
    user.restricted_warehouses.add(other_wh)
    with pytest.raises(PermissionDenied):
        documents.adjust(warehouse=wh, mode="modify", lines=[Line(variant, 1)], user=user)
    with pytest.raises(PermissionDenied):
        documents.transfer(origin=wh, destination=other_wh, lines=[Line(variant, 1)], user=user)


# ── CSV ──────────────────────────────────────────────────────────────────


def test_csv_with_unknown_sku_applies_nothing(owned, admin_user, wh, variant):
    with pytest.raises(StockError, match="No existe"):
        documents.import_adjustment("sku;cantidad\nBUZ-1;3\nNOPE;1\n", warehouse=wh, user=admin_user)
    assert level(variant, wh).on_hand == 20


def test_csv_ok_replaces_stock(owned, admin_user, wh, variant):
    documents.import_adjustment("sku;cantidad\nbuz-1;7\n", warehouse=wh, user=admin_user)
    assert level(variant, wh).on_hand == 7


def test_csv_transfer_rejects_zero(owned, admin_user, wh, other_wh, variant):
    with pytest.raises(StockError, match="mayor a 0"):
        documents.import_transfer("BUZ-1,0", origin=wh, destination=other_wh, user=admin_user)


# ── Depósitos ────────────────────────────────────────────────────────────


def test_cannot_deactivate_default_or_delete_with_movements(admin_user, wh, other_wh, variant):
    with pytest.raises(StockError, match="reservas"):
        documents.set_warehouse_active(wh, False, user=admin_user)
    with pytest.raises(StockError, match="no se puede borrar"):
        documents.delete_warehouse(wh)
    services.change_reserved(variant, other_wh, 0)
    with pytest.raises(StockError, match="movimientos"):
        documents.delete_warehouse(other_wh)
    unused = Warehouse.objects.create(code="X", name="Sin uso")
    documents.delete_warehouse(unused)
    assert not Warehouse.objects.filter(code="X").exists()


# ── Reservas y consumo ───────────────────────────────────────────────────


def test_order_reserves_then_dispatch_consumes(owned, wh, variant):
    doc = order_doc(variant)
    assert orders.reserve(doc) and orders.reserve(doc) is False  # idempotente
    lv = level(variant, wh)
    assert (lv.on_hand, lv.reserved, lv.available) == (20, 2, 18)
    assert orders.consume(doc) and orders.consume(doc) is False
    lv = level(variant, wh)
    assert (lv.on_hand, lv.reserved, lv.available) == (18, 0, 18)
    kinds = set(StockMovement.objects.filter(reference_id=str(doc.pk)).values_list("kind", flat=True))
    assert {"reservation", "release", "sale"} <= kinds


def test_cancel_before_dispatch_releases(owned, wh, variant):
    doc = order_doc(variant)
    orders.reserve(doc)
    assert orders.release(doc)
    lv = level(variant, wh)
    assert (lv.on_hand, lv.reserved) == (20, 0)


def test_full_order_does_not_touch_stock(owned, wh, variant):
    doc = order_doc(variant, channel="mercadolibre", method="me_full")
    assert orders.reserve(doc) is False and orders.consume(doc) is False
    assert level(variant, wh).on_hand == 20 and level(variant, wh).reserved == 0


def test_nothing_happens_while_contabilium_owns_stock(wh, variant):
    doc = order_doc(variant)
    assert orders.reserve(doc) is False and orders.consume(doc) is False
    assert level(variant, wh).reserved == 0


def test_status_changes_drive_stock(owned, wh, variant, admin_user):
    doc = order_doc(variant)
    orders.on_status_changed(SalesDocument, doc, old=None, new=states.NEW)
    assert level(variant, wh).reserved == 2
    orders.on_status_changed(SalesDocument, doc, old=states.READY, new=states.DISPATCHED)
    assert (level(variant, wh).on_hand, level(variant, wh).reserved) == (18, 0)


def test_return_restocks_only_resellable(owned, wh, variant):
    order = order_doc(variant, qty=3)
    ret = returns.create_expected(order, user=None, lines=list(order.lines.all()))
    line = ret.lines.get()
    line.condition = "resellable"
    line.quantity = Decimal(1)
    line.save()
    assert orders.restock_return(ret) == 1 and orders.restock_return(ret) == 0
    assert level(variant, wh).on_hand == 21
    line.condition = "damaged"
    line.save()
    assert StockMovement.objects.filter(kind="return").count() == 1


def test_admin_can_see_new_permissions(admin_user):
    for p in ("inventory.adjust_stock", "inventory.transfer_stock", "inventory.manage_warehouses"):
        assert admin_user.has_perm(p)


# ── Pantallas ────────────────────────────────────────────────────────────

from django.urls import reverse  # noqa: E402


def test_screens_require_permission(client, users_by_role):
    from apps.accounts.roles import VENDEDOR

    client.force_login(users_by_role[VENDEDOR])
    for name in ("inventory:warehouses", "inventory:adjust", "inventory:transfer"):
        assert client.get(reverse(name)).status_code == 403
    client.force_login(users_by_role[DEPOSITO])
    assert client.get(reverse("inventory:adjust")).status_code == 200
    assert client.get(reverse("inventory:transfer")).status_code == 200
    assert client.get(reverse("inventory:warehouses")).status_code == 403  # Depósito no administra depósitos


def test_warehouse_screens(admin_client):
    assert admin_client.get(reverse("inventory:warehouses")).status_code == 200
    r = admin_client.post(reverse("inventory:warehouse_create"), {"code": "dep2", "name": "Depósito 2"})
    assert r.status_code == 302 and Warehouse.objects.get(code="DEP2")
    wh = Warehouse.objects.get(code="DEP2")
    admin_client.post(reverse("inventory:warehouse_toggle", args=[wh.pk]))
    wh.refresh_from_db()
    assert not wh.is_active
    # Un depósito inactivo no puede ser el de reservas (auditoría de ventas, punto 18).
    refused = admin_client.post(
        reverse("inventory:warehouse_edit", args=[wh.pk]), {"code": "DEP2", "name": "D2", "is_default": "on"}
    )
    assert refused.status_code == 200 and not Warehouse.objects.get(pk=wh.pk).is_default
    admin_client.post(reverse("inventory:warehouse_toggle", args=[wh.pk]))  # se reactiva
    admin_client.post(
        reverse("inventory:warehouse_edit", args=[wh.pk]), {"code": "DEP2", "name": "D2", "is_default": "on"}
    )
    assert (
        Warehouse.objects.filter(is_default=True).count() == 1
        and Warehouse.objects.get(is_default=True) == wh
    )


def test_adjust_screen_preview_then_apply(owned, admin_client, wh, variant):
    data = {"warehouse": wh.pk, "mode": "modify", "lines": "BUZ-1;-4"}
    preview = admin_client.post(reverse("inventory:adjust"), {**data, "preview": "1"})
    assert preview.status_code == 200 and "OK" in preview.content.decode()
    assert level(variant, wh).on_hand == 20  # la vista previa no escribe
    applied = admin_client.post(reverse("inventory:adjust"), {**data, "apply": "1"})
    assert applied.status_code == 302 and level(variant, wh).on_hand == 16


def test_adjust_screen_blocks_whole_file_on_bad_row(owned, admin_client, wh, variant):
    r = admin_client.post(
        reverse("inventory:adjust"),
        {"warehouse": wh.pk, "mode": "replace", "lines": "BUZ-1;3\nNOPE;1", "apply": "1"},
    )
    assert r.status_code == 200 and "No se aplicó ninguna fila" in r.content.decode()
    assert level(variant, wh).on_hand == 20


def test_transfer_screen_and_pdf(owned, admin_client, wh, other_wh, variant):
    r = admin_client.post(
        reverse("inventory:transfer"),
        {"origin": wh.pk, "destination": other_wh.pk, "lines": "BUZ-1;5", "apply": "1"},
    )
    assert r.status_code == 302 and r.url.endswith("/remito/")
    pdf = admin_client.get(r.url)
    assert (
        pdf.status_code == 200
        and pdf["Content-Type"] == "application/pdf"
        and pdf.content.startswith(b"%PDF")
    )
    assert level(variant, other_wh).on_hand == 5


def test_adjust_screen_refuses_while_contabilium_owns(admin_client, wh, variant):
    r = admin_client.post(
        reverse("inventory:adjust"), {"warehouse": wh.pk, "mode": "replace", "lines": "BUZ-1;3", "apply": "1"}
    )
    assert r.status_code == 200 and "Contabilium" in r.content.decode() and level(variant, wh).on_hand == 20
