"""RC-02 (DDEV-100): motor contable. Los ejemplos numéricos son los de docs/contabilium/07-contabilidad.md §5.4."""

import re
from datetime import date
from decimal import Decimal as D
from pathlib import Path

import pytest

from apps.accounting import services
from apps.accounting.models import (
    Account,
    AccountRole,
    CostCenter,
    JournalEntry,
    PendingAccountingEvent,
    PostingRule,
)
from apps.accounting.services import AccountingError, AccountingEvent, PeriodClosed
from apps.alerts.models import Alert

pytestmark = pytest.mark.django_db
DAY = date(2026, 12, 9)


@pytest.fixture(autouse=True)
def on(settings):
    settings.ACCOUNTING_ENABLED = True


def center(name):
    return CostCenter.objects.get(name=name, parent__isnull=True).pk


def ev(event_type, key, comps, *, overrides=None, cc=None, on=DAY, desc="Prueba"):
    return AccountingEvent(
        event_type=event_type, source_key=key, occurred_on=on, description=desc,
        components={k: D(v) for k, v in comps.items()}, account_overrides=overrides or {},
        cost_center=center(cc) if cc else None,
    )  # fmt: skip


def lines(entry):
    return sorted(
        (ln.account.code, ln.debit, ln.credit, ln.cost_center.name if ln.cost_center else None)
        for ln in entry.lines.select_related("account", "cost_center")
    )


def expect(entry, *rows):
    want = sorted((c, D(d), D(h), cc) for c, d, h, cc in rows)
    assert lines(entry) == want
    assert sum(r[1] for r in want) == sum(r[2] for r in want)


def post(*args, **kw):
    entry = services.post_event(ev(*args, **kw))
    assert entry is not None, PendingAccountingEvent.objects.values_list("error", flat=True)
    return entry


# ── Un test por asiento tipo (ejemplos 1 a 19) ───────────────────────────


def test_ej1_factura_b_local():
    e = post("sale_invoice", "s:1", {"total": 121000, "net": 100000, "vat_21": 21000, "cogs": 45000},
             overrides={"ventas": "4.1.01"}, cc="Local")  # fmt: skip
    expect(e, ("1.1.02.01", 121000, 0, None), ("4.1.01", 0, 100000, "Local"), ("2.1.02.01", 0, 21000, None),
           ("5.1", 45000, 0, "Local"), ("1.1.04.01", 0, 45000, None))  # fmt: skip


def test_ej2_factura_a_mayorista_con_percepcion():
    e = post("sale_invoice", "s:2", {"total": 248000, "net": 200000, "vat_21": 42000, "perc_iibb": 6000, "cogs": 90000},
             overrides={"ventas": "4.1.03"}, cc="Mayorista")  # fmt: skip
    expect(e, ("1.1.02.01", 248000, 0, None), ("4.1.03", 0, 200000, "Mayorista"), ("2.1.02.01", 0, 42000, None),
           ("2.1.02.04", 0, 6000, None), ("5.1", 90000, 0, "Mayorista"), ("1.1.04.01", 0, 90000, None))  # fmt: skip


def test_ej3_mercado_libre_en_tres_pasos():
    a = post("sale_invoice", "s:3a", {"total": 121000, "net": 100000, "vat_21": 21000, "cogs": 45000},
             overrides={"deudores_por_ventas": "1.1.02.02"}, cc="Online")  # fmt: skip
    expect(a, ("1.1.02.02", 121000, 0, None), ("4.1.02", 0, 100000, "Online"), ("2.1.02.01", 0, 21000, None),
           ("5.1", 45000, 0, "Online"), ("1.1.04.01", 0, 45000, None))  # fmt: skip
    b = post("marketplace_settlement", "s:3b", {"net_received": 99220, "fees": 21780, "total": 121000})
    expect(b, ("1.1.01.04", 99220, 0, None), ("1.1.03.07", 21780, 0, None), ("1.1.02.02", 0, 121000, None))
    c = post(
        "marketplace_fee_invoice",
        "s:3c",
        {"commission": 13000, "shipping": 5000, "vat_21": 3780, "total": 21780},
        cc="Online",
    )
    expect(c, ("5.2.01", 13000, 0, "Online"), ("5.2.02", 5000, 0, "Online"), ("1.1.03.01", 3780, 0, None), ("1.1.03.07", 0, 21780, None))  # fmt: skip


def test_ej4_nota_de_credito_por_devolucion():
    e = post(
        "sale_credit_note", "nc:1", {"net": 20000, "vat_21": 4200, "total": 24200, "cogs": 9000}, cc="Local"
    )
    expect(e, ("4.1.04", 20000, 0, "Local"), ("2.1.02.01", 4200, 0, None), ("1.1.02.01", 0, 24200, None),
           ("1.1.04.01", 9000, 0, None), ("5.1", 0, 9000, "Local"))  # fmt: skip


def test_ej5_nota_de_debito():
    e = post("sale_debit_note", "nd:1", {"net": 10000, "vat_21": 2100, "total": 12100})
    expect(e, ("1.1.02.01", 12100, 0, None), ("4.3.01", 0, 10000, None), ("2.1.02.01", 0, 2100, None))


def test_ej6_cobranza_mixta():
    e = post("customer_receipt", "r:1", {"cash": 50000, "bank": 71000, "total": 121000})
    expect(e, ("1.1.01.01", 50000, 0, None), ("1.1.01.03", 71000, 0, None), ("1.1.02.01", 0, 121000, None))


def test_ej7_cobranza_con_retenciones_y_cheque():
    e = post(
        "customer_receipt",
        "r:2",
        {"bank": 162000, "cheques": 80000, "ret_iibb": 4000, "ret_gan": 2000, "total": 248000},
    )
    expect(e, ("1.1.01.03", 162000, 0, None), ("1.1.01.06", 80000, 0, None), ("1.1.03.05", 4000, 0, None),
           ("1.1.03.06", 2000, 0, None), ("1.1.02.01", 0, 248000, None))  # fmt: skip
    ok = post("cheque_cleared", "ch:1", {"amount": 80000})
    expect(ok, ("1.1.01.03", 80000, 0, None), ("1.1.01.06", 0, 80000, None))
    bad = post("cheque_rejected", "ch:2", {"amount": 80000})
    expect(bad, ("1.1.02.04", 80000, 0, None), ("1.1.01.06", 0, 80000, None))


def test_ej8_anticipo_y_su_aplicacion():
    e = post("customer_advance", "a:1", {"amount": 50000})
    expect(e, ("1.1.01.03", 50000, 0, None), ("2.1.01.03", 0, 50000, None))
    ap = post("customer_advance_apply", "a:2", {"amount": 50000})
    expect(ap, ("2.1.01.03", 50000, 0, None), ("1.1.02.01", 0, 50000, None))


def test_ej9_compra_de_mercaderia():
    e = post(
        "purchase_invoice",
        "c:1",
        {"net": 300000, "vat_21": 63000, "perc_iva": 9000, "perc_iibb": 6000, "total": 378000},
    )
    expect(e, ("1.1.04.01", 300000, 0, None), ("1.1.03.01", 63000, 0, None), ("1.1.03.03", 9000, 0, None),
           ("1.1.03.04", 6000, 0, None), ("2.1.01.01", 0, 378000, None))  # fmt: skip


def test_ej10_compra_de_un_servicio():
    e = post(
        "purchase_invoice",
        "c:2",
        {"net": 50000, "vat_21": 10500, "total": 60500},
        overrides={"compra": "5.2.03"},
        cc="Online",
    )
    expect(e, ("5.2.03", 50000, 0, "Online"), ("1.1.03.01", 10500, 0, None), ("2.1.01.01", 0, 60500, None))


def test_ej11_pago_a_proveedor_con_retencion():
    e = post("supplier_payment", "p:1", {"total": 378000, "bank": 372000, "ret_gan": 6000})
    expect(e, ("2.1.01.01", 378000, 0, None), ("1.1.01.03", 0, 372000, None), ("2.1.02.05", 0, 6000, None))


def test_ej12_egreso_de_caja():
    e = post("cash_expense", "k:1", {"amount": 5000}, overrides={"cuenta_elegida": "5.3.07"}, cc="Local")
    expect(e, ("5.3.07", 5000, 0, "Local"), ("1.1.01.01", 0, 5000, None))


def test_ej13_deposito_del_efectivo():
    e = post(
        "funds_transfer",
        "f:1",
        {"amount": 100000},
        overrides={"cuenta_destino": "1.1.01.03", "cuenta_origen": "1.1.01.01"},
    )
    expect(e, ("1.1.01.03", 100000, 0, None), ("1.1.01.01", 0, 100000, None))


def test_ej14_gastos_bancarios():
    e = post("bank_charges", "b:1", {"fee": 1000, "vat_21": 210, "tax": 600, "total": 1810})
    expect(
        e,
        ("5.4.01", 1000, 0, None),
        ("1.1.03.01", 210, 0, None),
        ("5.4.02", 600, 0, None),
        ("1.1.01.03", 0, 1810, None),
    )


def test_ej15_faltante_de_stock():
    e = post("stock_shortage", "st:1", {"amount": 12000}, cc="Local")
    expect(e, ("5.5.01", 12000, 0, "Local"), ("1.1.04.01", 0, 12000, None))
    sob = post("stock_surplus", "st:2", {"amount": 3000})
    expect(sob, ("1.1.04.01", 3000, 0, None), ("4.2.01", 0, 3000, None))


def test_ej16_cierre_de_caja_con_faltante():
    e = post("cash_close_shortage", "cc:1", {"amount": 500}, cc="Local")
    expect(e, ("5.5.03", 500, 0, "Local"), ("1.1.01.01", 0, 500, None))
    s = post("cash_close_surplus", "cc:2", {"amount": 200})
    expect(s, ("1.1.01.01", 200, 0, None), ("4.2.02", 0, 200, None))


def test_ej17_diferencia_de_cambio():
    e = post("supplier_payment_fx", "fx:1", {"total": 1000000, "fx_loss": 50000, "bank": 1050000})
    expect(e, ("2.1.01.01", 1000000, 0, None), ("5.4.04", 50000, 0, None), ("1.1.01.03", 0, 1050000, None))


def test_ej18_cierre_de_iva():
    e = post(
        "vat_settlement",
        "v:1",
        {"vat_debit": 400000, "vat_credit": 250000, "perc_iva": 9000, "payable": 141000},
    )
    expect(e, ("2.1.02.01", 400000, 0, None), ("1.1.03.01", 0, 250000, None), ("1.1.03.03", 0, 9000, None), ("2.1.02.02", 0, 141000, None))  # fmt: skip


def test_ej19_cierre_del_ejercicio():
    e = post(
        "fiscal_year_close",
        "y:1",
        {"sales": 10000000, "cogs": 4500000, "expenses": 3000000, "result": 2500000},
    )
    expect(
        e,
        ("4.1.02", 10000000, 0, None),
        ("5.1", 0, 4500000, None),
        ("5.3.04", 0, 3000000, None),
        ("3.5", 0, 2500000, None),
    )


# ── Garantías del motor ──────────────────────────────────────────────────

SALE = {"total": 121000, "net": 100000, "vat_21": 21000, "cogs": 45000}


def test_disabled_writes_nothing_and_does_not_fail(settings):
    settings.ACCOUNTING_ENABLED = False
    assert services.post_event(ev("sale_invoice", "x:1", SALE)) is None
    assert not JournalEntry.objects.exists() and not PendingAccountingEvent.objects.exists()


def test_same_source_key_posts_once():
    a = services.post_event(ev("sale_invoice", "dup:1", SALE))
    b = services.post_event(ev("sale_invoice", "dup:1", SALE))
    assert a.pk == b.pk and JournalEntry.objects.filter(source_key="dup:1").count() == 1


def test_reverse_creates_mirror_and_marks_original():
    original = post("sale_invoice", "rev:1", SALE, cc="Local")
    mirror = services.reverse_event("rev:1", "anulada", DAY)
    original.refresh_from_db()
    assert original.status == "reversed" and mirror.reverses == original
    flip = sorted((c, h, d, cc) for c, d, h, cc in lines(original))
    assert lines(mirror) == flip


def test_reprocess_after_reverse_makes_a_new_version():
    post("sale_invoice", "rev:2", SALE)
    services.reverse_event("rev:2", "corrección", DAY)
    again = services.post_event(ev("sale_invoice", "rev:2", SALE))
    assert again.version == 2 and again.status == "posted"


def test_automatic_entries_cannot_be_edited():
    entry = post("sale_invoice", "imm:1", SALE)
    entry.description = "otra cosa"
    with pytest.raises(ValueError):
        entry.save()
    line = entry.lines.first()
    line.debit = D(1)
    with pytest.raises(ValueError):
        line.save()


def test_missing_role_account_parks_event_with_alert_then_reprocess_posts():
    AccountRole.objects.filter(role="cmv").update(account=None)
    assert services.post_event(ev("sale_invoice", "pend:1", SALE)) is None
    pending = PendingAccountingEvent.objects.get(source_key="pend:1")
    assert "cmv" in pending.error and not JournalEntry.objects.exists()
    assert Alert.objects.filter(alert_type__code="accounting.entry_pending").exists()
    AccountRole.objects.filter(role="cmv").update(account=Account.objects.get(code="5.1"))
    report = services.reprocess()
    assert report.posted == 1 and JournalEntry.objects.filter(source_key="pend:1").exists()
    assert PendingAccountingEvent.objects.get(source_key="pend:1").resolved_at is not None


def test_unbalanced_event_is_not_saved():
    bad = {"total": 121000, "net": 100000, "vat_21": 20000}  # falta 1.000
    assert services.post_event(ev("sale_invoice", "unb:1", bad)) is None
    assert not JournalEntry.objects.exists()
    assert "no cierra" in PendingAccountingEvent.objects.get().error


def test_cents_difference_goes_to_rounding():
    e = post("sale_invoice", "rnd:1", {"total": "121.00", "net": "99.98", "vat_21": "21.00"})
    assert ("5.5.05", D("0.00"), D("0.02"), None) in lines(e)


def test_folder_account_is_refused_for_events():
    e = ev("sale_invoice", "fld:1", SALE, overrides={"ventas": "4.1"})
    assert services.post_event(e) is None and "carpeta" in PendingAccountingEvent.objects.get().error


def test_period_closed_blocks_posting_and_assert_open():
    cfg = services.get_settings()
    cfg.restriction_date = date(2026, 11, 30)
    cfg.save()
    with pytest.raises(PeriodClosed, match="cerrado"):
        services.assert_open(date(2026, 11, 29))
    services.assert_open(date(2026, 12, 1))
    assert services.post_event(ev("sale_invoice", "per:1", SALE, on=date(2026, 11, 29))) is None
    assert "cerrado" in PendingAccountingEvent.objects.get().error
    assert services.post_event(ev("sale_invoice", "per:2", SALE, on=date(2026, 12, 1))) is not None


def test_channel_cost_centers():
    for channel, name in [
        ("mercadolibre", "Online"),
        ("tiendanube", "Online"),
        ("mayorista", "Mayorista"),
        ("manual", "Local"),
    ]:
        assert services.cost_center_for_channel(channel).name == name
    assert services.cost_center_for_channel("canal-nuevo").name == "General"


# ── Asientos manuales ────────────────────────────────────────────────────


def acc(code):
    return Account.objects.get(code=code)


def test_manual_entry_rules(admin_user):
    day = DAY
    ok = services.create_manual_entry(
        on_date=day, description="Alquiler", user=admin_user,
        lines=[(acc("5.3.03"), 1000, 0, CostCenter.objects.get(name="Local", parent__isnull=True)), (acc("1.1.01.03"), 0, 1000, None)],
    )  # fmt: skip
    assert ok.is_manual and ok.lines.count() == 2
    with pytest.raises(AccountingError, match="carpeta"):
        services.create_manual_entry(
            on_date=day,
            description="x",
            user=admin_user,
            lines=[(acc("5.3"), 10, 0, None), (acc("1.1.01.03"), 0, 10, None)],
        )
    with pytest.raises(AccountingError, match="automáticos"):
        services.create_manual_entry(
            on_date=day,
            description="x",
            user=admin_user,
            lines=[(acc("2.1.01.01"), 10, 0, None), (acc("1.1.01.03"), 0, 10, None)],
        )
    with pytest.raises(AccountingError, match="no cierra"):
        services.create_manual_entry(
            on_date=day,
            description="x",
            user=admin_user,
            lines=[(acc("5.3.03"), 10, 0, None), (acc("1.1.01.03"), 0, 9, None)],
        )
    with pytest.raises(AccountingError, match="resultado"):
        services.create_manual_entry(
            on_date=day,
            description="x",
            user=admin_user,
            lines=[(acc("1.1.01.01"), 10, 0, CostCenter.objects.first()), (acc("1.1.01.03"), 0, 10, None)],
        )


def test_only_manual_entries_can_be_deleted(admin_user):
    auto = post("sale_invoice", "del:1", SALE)
    with pytest.raises(AccountingError, match="revierten"):
        services.delete_manual_entry(auto, user=admin_user)
    manual = services.create_manual_entry(
        on_date=DAY,
        description="m",
        user=admin_user,
        lines=[(acc("5.3.03"), 5, 0, None), (acc("1.1.01.03"), 0, 5, None)],
    )
    services.delete_manual_entry(manual, user=admin_user)
    assert not JournalEntry.objects.filter(pk=manual.pk).exists()


# ── Datos cargados y aislamiento ─────────────────────────────────────────


def test_seed_is_complete():
    assert Account.objects.filter(code__in=["1", "2", "3", "4", "5"]).count() == 5
    assert CostCenter.objects.filter(parent__isnull=True).count() == 4
    assert all(
        CostCenter.objects.filter(parent=c).count() == 1
        for c in CostCenter.objects.filter(parent__isnull=True)
    )
    missing = [
        r for r in AccountRole.objects.filter(account__isnull=True) if not r.role.startswith("cuenta_")
    ]
    assert not missing
    for rule in PostingRule.objects.all():  # cada rol de cada regla existe
        for spec in rule.lines:
            assert AccountRole.objects.filter(role=spec["role"]).exists(), spec


def test_accounting_does_not_import_other_modules_models():
    root = Path(__file__).resolve().parent.parent / "apps" / "accounting"
    banned = re.compile(r"(from|import)\s+apps\.(sales|inventory|wholesale|integrations|catalog|customers)")
    offenders = [
        p.name
        for p in root.rglob("*.py")
        if "migrations" not in p.parts and banned.search(p.read_text(encoding="utf-8"))
    ]
    assert not offenders, offenders


# ── Pantallas ────────────────────────────────────────────────────────────


def test_screens_open_for_admin(admin_client):
    for name in (
        "ledger",
        "accounts",
        "roles",
        "pending",
        "manual_entry",
        "cost_centers",
        "settings",
        "account_create",
    ):
        from django.urls import reverse

        assert admin_client.get(reverse(f"accounting:{name}")).status_code == 200, name


def test_screens_closed_to_roles_without_permission(client, users_by_role):
    from django.urls import reverse

    client.force_login(users_by_role["Depósito"])
    assert client.get(reverse("accounting:ledger")).status_code == 403
    assert client.get(reverse("accounting:settings")).status_code == 403


def test_manual_entry_screen_creates_entry(admin_client):
    from django.urls import reverse

    a, b = acc("5.3.03"), acc("1.1.01.03")
    resp = admin_client.post(
        reverse("accounting:manual_entry"),
        {
            "date": "2026-12-09",
            "description": "Alquiler",
            "account_0": a.pk,
            "debit_0": "1.000,50",
            "account_1": b.pk,
            "credit_1": "1000.50",
        },
    )
    assert resp.status_code == 302
    entry = JournalEntry.objects.get(description="Alquiler")
    assert sum(ln.debit for ln in entry.lines.all()) == D("1000.50")


def test_manual_entry_screen_shows_unbalanced_error(admin_client):
    from django.urls import reverse

    resp = admin_client.post(
        reverse("accounting:manual_entry"),
        {
            "date": "2026-12-09",
            "description": "x",
            "account_0": acc("5.3.03").pk,
            "debit_0": "10",
            "account_1": acc("1.1.01.03").pk,
            "credit_1": "9",
        },
    )
    assert resp.status_code == 200 and "no cierra" in resp.content.decode()
    assert not JournalEntry.objects.exists()


def test_roles_screen_saves_and_pending_screen_reprocesses(admin_client):
    from django.urls import reverse

    role = AccountRole.objects.get(role="cmv")
    role.account = None
    role.save()
    services.post_event(ev("sale_invoice", "scr:1", SALE))
    assert "cmv" in admin_client.get(reverse("accounting:pending")).content.decode()
    admin_client.post(reverse("accounting:roles"), {f"role_{role.pk}": Account.objects.get(code="5.1").pk})
    role.refresh_from_db()
    assert role.account.code == "5.1"
    admin_client.post(reverse("accounting:pending"))  # sin tildar nada no reprocesa
    assert not JournalEntry.objects.filter(source_key="scr:1").exists()
    admin_client.post(reverse("accounting:pending"), {"all": "1"})
    assert JournalEntry.objects.filter(source_key="scr:1").exists()


def test_cost_center_with_items_cannot_be_deleted(admin_client):
    from django.urls import reverse

    online = CostCenter.objects.get(name="Online", parent__isnull=True)
    resp = admin_client.post(reverse("accounting:cost_center_delete", args=[online.pk]), follow=True)
    assert "ítems" in resp.content.decode() and CostCenter.objects.filter(pk=online.pk).exists()
    new = CostCenter.objects.create(name="Eventos")
    admin_client.post(reverse("accounting:cost_center_delete", args=[new.pk]))
    assert not CostCenter.objects.filter(pk=new.pk).exists()


def test_settings_screen_saves_restriction_date(admin_client):
    from django.urls import reverse

    admin_client.post(reverse("accounting:settings"), {"restriction_date": "2026-11-30"})
    assert services.get_settings().restriction_date == date(2026, 11, 30)
