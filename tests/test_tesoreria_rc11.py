"""RC-11 (DDEV-109): tesorería. Cajas, bancos y billeteras, movimientos de solo altas, transferencias,
cobros que impactan en tesorería, importación de extracto y conciliación.

Los números salen de docs/contabilium/05-tesoreria-pos.md (sección 5 y tickets T1, T2 y T4).
"""

import re
from datetime import timedelta
from decimal import Decimal as D
from pathlib import Path

import pytest
from django.contrib.auth.models import Permission
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError
from django.urls import reverse
from django.utils import timezone

from apps.accounting import services as accounting
from apps.accounting.models import Account, JournalEntry
from apps.accounts.roles import ADMIN, DEPOSITO, VENDEDOR, VENTAS
from apps.alerts.models import Alert, AlertType
from apps.audit.models import AuditLog
from apps.sales import manual
from apps.sales.models import Payment, SalesDocument
from apps.treasury import services, statements
from apps.treasury.models import (
    CollectionRule,
    Concept,
    FundsTransfer,
    Movement,
    StatementLine,
    TreasuryAccount,
)
from apps.treasury.services import TreasuryError
from apps.wholesale import payments as wholesale_payments
from tests.test_mayorista_operacion import _clear_cache, customer, malla, order_for, staff  # noqa: F401

pytestmark = pytest.mark.django_db

IN, OUT = Movement.Direction.IN, Movement.Direction.OUT


def today():
    return timezone.localdate()


def days_ago(n):
    return today() - timedelta(days=n)


@pytest.fixture
def admin(admin_user):
    return admin_user


@pytest.fixture
def caja():
    return TreasuryAccount.objects.create(name="Caja del local", kind="cash", opening_date=days_ago(60))


@pytest.fixture
def banco():
    return TreasuryAccount.objects.create(
        name="Banco Nación", kind="bank", bank_name="Nación", opening_date=days_ago(60)
    )


@pytest.fixture
def mp():
    return TreasuryAccount.objects.create(name="Mercado Pago", kind="wallet", opening_date=days_ago(60))


def add(account, direction, amount, on=None, **kw):
    return services.record_movement(
        account, date=on or today(), direction=direction, amount=D(str(amount)), **kw
    )


# ── Saldos y validaciones (T1) ───────────────────────────────────────────────


def test_saldo_de_ejemplo_del_documento(caja):
    assert services.balance(caja) == D("0")
    add(caja, IN, 50000)
    add(caja, OUT, 12000)
    assert services.balance(caja) == D("38000.00")


def test_el_saldo_incluye_el_saldo_inicial_y_se_calcula_a_una_fecha(caja):
    caja.opening_balance = D("1000")
    caja.save()
    add(caja, IN, 500, on=days_ago(10))
    add(caja, OUT, 200, on=days_ago(2))
    assert services.balance(caja) == D("1300")
    assert services.balance(caja, on=days_ago(5)) == D("1500")
    assert services.balances()[caja.pk] == D("1300")


@pytest.mark.parametrize("amount", ["0", "-5", "10.001", "abc"])
def test_importe_invalido_se_rechaza(caja, amount):
    with pytest.raises(TreasuryError):
        services.record_movement(caja, date=today(), direction=IN, amount=amount)
    assert not Movement.objects.exists()


def test_fecha_futura_y_anterior_al_saldo_inicial_se_rechazan(caja):
    with pytest.raises(TreasuryError, match="futura"):
        add(caja, IN, 100, on=today() + timedelta(days=1))
    with pytest.raises(TreasuryError, match="anterior al saldo inicial"):
        add(caja, IN, 100, on=days_ago(61))


def test_cuenta_inactiva_no_admite_fecha_desde_su_baja(caja):
    add(caja, IN, 100, on=days_ago(10))
    caja.is_active, caja.deactivated_on = False, days_ago(5)
    caja.save()
    add(caja, IN, 50, on=days_ago(6))  # antes de la baja: se puede
    with pytest.raises(TreasuryError, match="inactiva"):
        add(caja, IN, 50, on=days_ago(5))
    with pytest.raises(TreasuryError, match="inactiva"):
        add(caja, IN, 50)


def test_el_movimiento_no_se_edita_ni_se_borra(caja):
    m = add(caja, IN, 100)
    m.amount = D("999")
    with pytest.raises(ValueError, match="contramovimiento"):
        m.save()
    with pytest.raises(ValueError, match="contramovimiento"):
        m.delete()
    with pytest.raises(IntegrityError):  # la base también lo exige
        Movement.objects.create(account=caja, date=today(), direction=IN, amount=D("0"))


def test_desactivar_una_cuenta_con_medio_de_cobro_se_rechaza(caja):
    CollectionRule.objects.create(method="cash", account=caja)
    caja.is_active = False
    with pytest.raises(TreasuryError, match="medio de cobro"):
        services.apply_active_change(caja, was_active=True)
    CollectionRule.objects.update(is_active=False)
    services.apply_active_change(caja, was_active=True)
    assert caja.deactivated_on == today()


# ── Revertir ─────────────────────────────────────────────────────────────────


def test_revertir_pide_motivo_crea_contramovimiento_y_audita(caja, admin):
    original = add(caja, IN, 50000)
    assert services.balance(caja) == D("50000")
    with pytest.raises(TreasuryError, match="motivo"):
        services.revert_movement(original, reason="  ", user=admin)
    counter = services.revert_movement(original, reason="Lo cargué dos veces", user=admin)
    assert counter.reverses_id == original.pk and counter.direction == OUT and counter.amount == D("50000")
    assert counter.origin == Movement.Origin.REVERSAL
    assert services.balance(caja) == D("0")  # el saldo queda como antes
    assert Movement.objects.filter(account=caja).count() == 2  # no se borró nada
    log = AuditLog.objects.get(action="treasury.movement_reverted")
    assert log.after["motivo"] == "Lo cargué dos veces"
    with pytest.raises(TreasuryError, match="ya fue revertido"):
        services.revert_movement(original, reason="otra vez", user=admin)
    with pytest.raises(TreasuryError, match="contramovimiento"):
        services.revert_movement(counter, reason="no", user=admin)


def test_revertir_funciona_aunque_la_cuenta_se_haya_desactivado(caja, admin):
    original = add(caja, IN, 100)
    caja.is_active, caja.deactivated_on = False, days_ago(1)
    caja.save()
    services.revert_movement(original, reason="Error", user=admin)
    assert services.balance(caja) == D("0")


# ── Transferencias (T1) ──────────────────────────────────────────────────────


def test_transferencia_deja_menos_x_en_origen_y_mas_x_en_destino(caja, banco, admin):
    add(caja, IN, 80000)
    t = services.add_transfer(
        caja, banco, date=today(), amount=D("30000"), description="Depósito", user=admin
    )
    assert services.balance(caja) == D("50000") and services.balance(banco) == D("30000")
    legs = list(t.legs.order_by("id"))
    assert [(m.account_id, m.direction) for m in legs] == [(caja.pk, OUT), (banco.pk, IN)]
    assert all(m.origin == Movement.Origin.TRANSFER for m in legs)
    assert AuditLog.objects.filter(action="treasury.transfer_created").exists()


def test_transferencia_con_origen_igual_a_destino_se_rechaza(caja, admin):
    with pytest.raises(TreasuryError, match="no puede ser igual"):
        services.add_transfer(caja, caja, date=today(), amount=D("10"), user=admin)
    assert not FundsTransfer.objects.exists() and not Movement.objects.exists()


def test_transferencia_es_atomica_si_falla_la_segunda_pata(caja, banco, admin, monkeypatch):
    real = services.record_movement
    calls = []

    def flaky(*args, **kwargs):
        calls.append(1)
        if len(calls) == 2:
            raise TreasuryError("falló")
        return real(*args, **kwargs)

    monkeypatch.setattr(services, "record_movement", flaky)
    with pytest.raises(TreasuryError):
        services.add_transfer(caja, banco, date=today(), amount=D("10"), user=admin)
    assert not FundsTransfer.objects.exists() and not Movement.objects.exists()


def test_transferencia_a_cuenta_inactiva_o_con_importe_invalido(caja, banco, admin):
    with pytest.raises(TreasuryError, match="mayor a 0"):
        services.add_transfer(caja, banco, date=today(), amount=D("0"), user=admin)
    banco.is_active, banco.deactivated_on = False, days_ago(1)
    banco.save()
    with pytest.raises(TreasuryError, match="inactiva"):
        services.add_transfer(caja, banco, date=today(), amount=D("10"), user=admin)
    assert not Movement.objects.exists()


def test_revertir_transferencia_revierte_las_dos_patas(caja, banco, admin):
    add(caja, IN, 1000)
    t = services.add_transfer(caja, banco, date=today(), amount=D("400"), user=admin)
    leg = t.legs.first()
    with pytest.raises(TreasuryError, match="transferencia completa"):
        services.revert_movement(leg, reason="x", user=admin)
    services.revert_transfer(t, reason="Me equivoqué de cuenta", user=admin)
    assert services.balance(caja) == D("1000") and services.balance(banco) == D("0")
    t.refresh_from_db()
    assert t.reverted_at and t.revert_reason == "Me equivoqué de cuenta"
    with pytest.raises(TreasuryError, match="ya fue revertida"):
        services.revert_transfer(t, reason="otra", user=admin)


# ── Cobros que impactan en tesorería (T2) ────────────────────────────────────


def manual_order(total="1000", channel="manual"):
    from apps.integrations.models import Channel

    return SalesDocument.objects.create(
        channel=Channel.objects.get(code=channel),
        status="new",
        issued_at=timezone.now(),
        total=D(total),
        channel_reference="M-1",
    )


def test_sin_regla_el_cobro_no_genera_movimiento(admin):
    doc = manual_order()
    manual.update_payment(doc, paid=True, method="cash", user=admin)
    assert not Movement.objects.exists()
    assert doc.payments.get().status == Payment.Status.CONFIRMED


def test_cobro_manual_genera_ingreso_es_idempotente_y_se_revierte(admin, caja):
    CollectionRule.objects.create(method="cash", account=caja)
    doc = manual_order("100000")
    manual.update_payment(doc, paid=True, method="cash", user=admin)
    m = Movement.objects.get()
    assert (m.account_id, m.direction, m.amount) == (caja.pk, IN, D("100000"))
    assert m.origin == Movement.Origin.PAYMENT and m.source_ref == f"payment:{doc.payments.get().pk}"
    assert "M-1" in m.description
    manual.update_payment(doc, paid=True, method="cash", user=admin)  # confirmar de nuevo no duplica
    assert Movement.objects.count() == 1 and services.balance(caja) == D("100000")
    manual.update_payment(doc, paid=False, method="cash", user=admin)  # vuelve a pendiente: contramovimiento
    assert services.balance(caja) == D("0") and Movement.objects.count() == 2
    manual.update_payment(doc, paid=True, method="cash", user=admin)  # y se puede volver a cobrar
    assert services.balance(caja) == D("100000") and Movement.objects.count() == 3


def test_cambiar_el_medio_mueve_el_ingreso_a_la_otra_cuenta(admin, caja, banco):
    CollectionRule.objects.create(method="cash", account=caja)
    CollectionRule.objects.create(method="transfer", account=banco)
    doc = manual_order("2500")
    manual.update_payment(doc, paid=True, method="cash", user=admin)
    manual.update_payment(doc, paid=True, method="transfer", user=admin)
    assert services.balance(caja) == D("0") and services.balance(banco) == D("2500")


def test_cada_medio_va_a_su_cuenta_por_defecto(admin, caja, banco, mp):
    CollectionRule.objects.create(method="cash", account=caja)
    CollectionRule.objects.create(method="transfer", account=banco)
    CollectionRule.objects.create(method="mercadopago", account=mp)
    for method, account in (("cash", caja), ("transfer", banco), ("mercadopago", mp)):
        manual.update_payment(manual_order("100"), paid=True, method=method, user=admin)
        assert services.balance(account) == D("100"), method


def test_una_regla_inactiva_no_cobra(admin, caja):
    CollectionRule.objects.create(method="cash", account=caja, is_active=False)
    manual.update_payment(manual_order(), paid=True, method="cash", user=admin)
    assert not Movement.objects.exists()


def test_si_tesoreria_falla_el_pago_igual_se_confirma_y_avisa(admin, caja):
    CollectionRule.objects.create(method="cash", account=caja)
    TreasuryAccount.objects.filter(pk=caja.pk).update(opening_date=today() + timedelta(days=1))
    doc = manual_order()
    manual.update_payment(doc, paid=True, method="cash", user=admin)
    assert doc.payments.get().status == Payment.Status.CONFIRMED
    assert not Movement.objects.exists()
    assert Alert.objects.filter(alert_type__code="treasury.collection_failed").count() == 1


def test_efectivo_mayorista_cobrado_al_entregar_ingresa_en_la_caja(customer, malla, staff, caja):  # noqa: F811
    CollectionRule.objects.create(method="cash", account=caja)
    _, variants = malla
    doc = order_for(
        customer,
        malla,
        items={next(iter(variants.values())): 1},
        payment="cash",
        delivery="pickup",
        carrier="",
    )
    wholesale_payments.mark_cash_collected(doc, user=staff[ADMIN])
    doc.refresh_from_db()
    m = Movement.objects.get()
    assert m.account_id == caja.pk and m.amount == doc.total and m.direction == IN
    assert m.source_ref.startswith("payment:")


def test_transferencia_mayorista_confirmada_ingresa_en_el_banco(customer, malla, staff, banco):  # noqa: F811
    CollectionRule.objects.create(method="transfer", account=banco)
    doc = order_for(customer, malla)
    wholesale_payments.confirm_payment(doc, user=staff[ADMIN])
    doc.refresh_from_db()
    assert services.balance(banco) == doc.total and Movement.objects.count() == 1


# ── Importación de extracto (T4) ─────────────────────────────────────────────

CSV = (
    "Fecha;Concepto;Importe;Referencia\n"
    "01/12/2026;Transferencia recibida;15.000,50;TR-1\n"
    "02/12/2026;Comisión de mantenimiento;-1.200,00;\n"
    "03/12/2026;Impuesto ley 25413;-90,75;IMP-3\n"
)


def fix_dates(text):
    """Las fechas del CSV de ejemplo son relativas a hoy para que no caduquen."""
    for old, n in (("01/12/2026", 6), ("02/12/2026", 5), ("03/12/2026", 4)):
        text = text.replace(old, days_ago(n).strftime("%d/%m/%Y"))
    return text


def test_parser_lee_importes_con_signo_y_formato_argentino():
    rows = statements.parse_statement(fix_dates(CSV))
    assert [r.amount for r in rows] == [D("15000.50"), D("-1200.00"), D("-90.75")]
    assert all(r.ok for r in rows) and rows[0].reference == "TR-1"


@pytest.mark.parametrize(
    "text,expected",
    [
        ("1.234,56", "1234.56"),
        ("1234.56", "1234.56"),
        ("1.234", "1234"),
        ("12,5", "12.5"),
        ("-3,00", "-3.00"),
        ("$ 1.000.000,00", "1000000.00"),
        ("(50,00)", "-50.00"),
    ],
)
def test_parse_amount(text, expected):
    assert statements.parse_amount(text) == D(expected)


def test_parser_con_columna_tipo_y_con_debito_y_credito():
    d = days_ago(1)
    tipo = f"Fecha,Concepto,Importe,Tipo de movimiento,Ticket\n{d.isoformat()},Venta,100.50,Ingreso,A1\n{d.isoformat()},Gasto,20,egreso,\n"
    rows = statements.parse_statement(tipo)
    assert [r.amount for r in rows] == [D("100.50"), D("-20")] and rows[0].reference == "A1"
    f = d.strftime("%d/%m/%Y")
    dc = f"Fecha;Descripción;Débito;Crédito\n{f};Cobro;;500,00\n{f};Pago;75,00;\n"
    assert [r.amount for r in statements.parse_statement(dc)] == [D("500"), D("-75")]


def test_fila_mal_formada_no_graba_ninguna_y_marca_el_error_en_su_fila(banco, admin):
    text = fix_dates(CSV) + "mañana;Algo;abc;\n"
    rows = statements.parse_statement(text)
    assert [r.ok for r in rows] == [True, True, True, False]
    assert rows[3].number == 5 and any("fecha" in e for e in rows[3].errors)
    with pytest.raises(statements.StatementError, match="no se importó nada"):
        statements.import_statement(banco, text, file_name="x.csv", user=admin)
    assert not StatementLine.objects.exists()


def test_columnas_obligatorias_y_archivo_vacio():
    with pytest.raises(statements.StatementError, match="Concepto"):
        statements.parse_statement("Fecha;Importe\n01/01/2026;5\n")
    with pytest.raises(statements.StatementError, match="Importe"):
        statements.parse_statement("Fecha;Concepto\n01/01/2026;x\n")
    with pytest.raises(statements.StatementError, match="vacío"):
        statements.decode(b"   ")
    with pytest.raises(statements.StatementError, match="1 MB"):
        statements.decode(b"x" * 1_000_001)


def test_importe_cero_fecha_futura_y_tipo_desconocido_dan_error():
    fut = (today() + timedelta(days=2)).strftime("%d/%m/%Y")
    rows = statements.parse_statement(
        f"Fecha;Concepto;Importe;Tipo\n{fut};A;5;ingreso\n{fut};B;0;\n{fut};C;5;raro\n"
    )
    assert all(not r.ok for r in rows)


def test_importar_dos_veces_el_mismo_extracto_no_duplica(banco, admin):
    text = fix_dates(CSV)
    first = statements.import_statement(banco, text, file_name="dic.csv", user=admin)
    assert (first.imported_rows, first.skipped_rows) == (3, 0)
    second = statements.import_statement(banco, text, file_name="dic.csv", user=admin)
    assert (second.imported_rows, second.skipped_rows) == (0, 3)
    assert StatementLine.objects.count() == 3
    assert AuditLog.objects.filter(action="treasury.statement_imported").count() == 2


def test_dos_filas_iguales_en_el_mismo_archivo_se_importan_las_dos(banco, admin):
    d = days_ago(2).strftime("%d/%m/%Y")
    text = f"Fecha;Concepto;Importe\n{d};Comisión;-10,00\n{d};Comisión;-10,00\n"
    statements.import_statement(banco, text, file_name="a.csv", user=admin)
    assert StatementLine.objects.count() == 2
    statements.import_statement(banco, text, file_name="a.csv", user=admin)
    assert StatementLine.objects.count() == 2


def test_el_mismo_extracto_en_otra_cuenta_si_se_importa(banco, mp, admin):
    text = fix_dates(CSV)
    statements.import_statement(banco, text, file_name="a.csv", user=admin)
    statements.import_statement(mp, text, file_name="a.csv", user=admin)
    assert StatementLine.objects.count() == 6


# ── Conciliación ─────────────────────────────────────────────────────────────


def load_statement(banco, admin):
    statements.import_statement(banco, fix_dates(CSV), file_name="dic.csv", user=admin)
    return {line.reference or line.description: line for line in StatementLine.objects.all()}


def test_concilia_un_movimiento_con_su_linea(banco, admin):
    lines = load_statement(banco, admin)
    mov = add(banco, IN, "15000.50", on=days_ago(6), description="Cobro")
    overview = statements.overview(banco)
    item = next(i for i in overview["lines"] if i["line"].pk == lines["TR-1"].pk)
    assert item["candidates"] == [mov] and item["sure"]
    statements.reconcile(lines["TR-1"], mov, user=admin)
    lines["TR-1"].refresh_from_db()
    assert lines["TR-1"].movement_id == mov.pk and lines["TR-1"].reconciled_by == admin
    assert statements.overview(banco)["reconciled"] == 1
    assert mov not in statements.overview(banco)["movements"]
    assert AuditLog.objects.filter(action="treasury.reconciled").exists()


def test_no_concilia_importe_distinto_ni_signo_opuesto_ni_otra_cuenta(banco, mp, admin):
    lines = load_statement(banco, admin)
    ingreso = add(banco, IN, 15000, on=days_ago(6))
    egreso = add(banco, OUT, "15000.50", on=days_ago(6))
    otra = add(mp, IN, "15000.50", on=days_ago(6))
    for bad in (ingreso, egreso, otra):
        with pytest.raises(TreasuryError):
            statements.reconcile(lines["TR-1"], bad, user=admin)
    first = next(i for i in statements.overview(banco)["lines"] if i["line"].pk == lines["TR-1"].pk)
    assert first["candidates"] == []


def test_una_linea_o_un_movimiento_no_se_concilian_dos_veces(banco, admin):
    d = days_ago(2).strftime("%d/%m/%Y")
    text = f"Fecha;Concepto;Importe\n{d};A;-10,00\n{d};B;-10,00\n"
    statements.import_statement(banco, text, file_name="a.csv", user=admin)
    a, b = StatementLine.objects.order_by("id")
    mov = add(banco, OUT, 10, on=days_ago(2))
    statements.reconcile(a, mov, user=admin)
    with pytest.raises(TreasuryError, match="ya está conciliada"):
        statements.reconcile(a, add(banco, OUT, 10, on=days_ago(2)), user=admin)
    with pytest.raises(TreasuryError, match="ya está conciliado"):
        statements.reconcile(b, mov, user=admin)


def test_desconciliar_y_no_revertir_lo_conciliado(banco, admin):
    lines = load_statement(banco, admin)
    mov = add(banco, IN, "15000.50", on=days_ago(6))
    statements.reconcile(lines["TR-1"], mov, user=admin)
    with pytest.raises(TreasuryError, match="desconcilialo"):
        services.revert_movement(mov, reason="x", user=admin)
    statements.unreconcile(lines["TR-1"], user=admin)
    services.revert_movement(mov, reason="x", user=admin)
    with pytest.raises(TreasuryError, match="no está conciliada"):
        statements.unreconcile(lines["TR-1"], user=admin)


def test_conciliar_solo_los_pares_seguros(banco, admin):
    lines = load_statement(banco, admin)
    sure = add(banco, IN, "15000.50", on=days_ago(5))  # a un día de la línea
    far = add(banco, OUT, "1200", on=days_ago(40))  # muy lejos
    twin_a = add(banco, OUT, "90.75", on=days_ago(4))
    twin_b = add(banco, OUT, "90.75", on=days_ago(4))  # dos candidatos para la misma línea: ambiguo
    assert statements.auto_reconcile(banco, user=admin) == 1
    lines["TR-1"].refresh_from_db()
    assert lines["TR-1"].movement_id == sure.pk
    for m in (far, twin_a, twin_b):
        assert not StatementLine.objects.filter(movement=m).exists()


def test_los_contramovimientos_y_revertidos_no_son_candidatos(banco, admin):
    load_statement(banco, admin)
    original = add(banco, IN, "15000.50", on=days_ago(6))
    services.revert_movement(original, reason="mal", user=admin)
    assert statements.overview(banco)["movements"] == []


def test_crear_movimiento_desde_la_linea_lo_concilia(banco, admin):
    lines = load_statement(banco, admin)
    line = lines["Comisión de mantenimiento"]
    concept = Concept.objects.get(name="Comisiones bancarias")
    mov = statements.movement_from_line(line, concept=concept, user=admin)
    assert (mov.direction, mov.amount, mov.origin, mov.concept) == (
        OUT,
        D("1200"),
        Movement.Origin.IMPORT,
        concept,
    )
    assert services.balance(banco) == D("-1200")
    assert StatementLine.objects.get(pk=line.pk).movement_id == mov.pk
    with pytest.raises(TreasuryError, match="ya está conciliada"):
        statements.movement_from_line(line, concept=concept, user=admin)


# ── Saldos de liquidez ───────────────────────────────────────────────────────


def test_saldos_de_liquidez_suman_igual_que_los_saldos_de_las_cuentas(caja, banco, admin):
    caja.opening_balance = D("100")
    caja.save()
    add(caja, IN, 1000, on=days_ago(20))
    add(caja, OUT, 300, on=days_ago(3))
    services.add_transfer(caja, banco, date=days_ago(2), amount=D("200"), user=admin)
    rows = {r["account"].pk: r for r in services.liquidity(days_ago(10), today())}
    assert rows[caja.pk]["start"] == D("1100") and rows[caja.pk]["income"] == D("0")
    assert rows[caja.pk]["expense"] == D("500") and rows[caja.pk]["end"] == D("600")
    assert rows[banco.pk]["income"] == D("200") and rows[banco.pk]["end"] == D("200")
    balances = services.balances()
    assert all(r["end"] == balances[pk] for pk, r in rows.items())


# ── Contabilidad (post_event) ────────────────────────────────────────────────


def test_con_contabilidad_apagada_no_se_genera_asiento(caja, settings):
    settings.ACCOUNTING_ENABLED = False
    caja.ledger_account_code = "1.1.01.01"
    caja.save()
    add(caja, IN, 100, counter_account_code="4.1.02")
    assert not JournalEntry.objects.exists()


def test_con_contabilidad_encendida_el_movimiento_genera_asiento_y_la_reversion_lo_contraasienta(
    caja, admin, settings
):
    settings.ACCOUNTING_ENABLED = True
    accounting.get_settings()
    caja.ledger_account_code = "1.1.01.01"
    caja.save()
    income = Account.objects.get(code="4.1.02")
    m = add(caja, IN, 700, counter_account_code=income.code, description="Venta suelta")
    entry = JournalEntry.objects.get(source_key=f"treasury:movement:{m.pk}")
    debit = {line.account.code: line.debit for line in entry.lines.all() if line.debit}
    assert debit == {"1.1.01.01": D("700")}
    services.revert_movement(m, reason="Error", user=admin)
    entry.refresh_from_db()
    assert entry.status == "reversed"
    count = JournalEntry.objects.count()
    add(caja, IN, 50)  # sin contrapartida no hay asiento
    assert JournalEntry.objects.count() == count


def test_transferencia_con_cuentas_contables_genera_el_asiento_de_fondos(caja, banco, admin, settings):
    settings.ACCOUNTING_ENABLED = True
    accounting.get_settings()
    caja.ledger_account_code, banco.ledger_account_code = "1.1.01.01", "1.1.01.03"
    caja.save()
    banco.save()
    add(caja, IN, 500)
    t = services.add_transfer(caja, banco, date=today(), amount=D("300"), user=admin)
    entry = JournalEntry.objects.get(source_key=f"treasury:transfer:{t.pk}")
    assert {line.account.code: line.debit for line in entry.lines.all() if line.debit} == {
        "1.1.01.03": D("300")
    }
    assert {line.account.code: line.credit for line in entry.lines.all() if line.credit} == {
        "1.1.01.01": D("300")
    }


def test_limites_entre_apps():
    base = Path(__file__).resolve().parent.parent / "apps"
    banned = re.compile(
        r"(from|import)\s+apps\.(sales\.models|wholesale|inventory|integrations|catalog|customers|accounting\.models)"
    )
    offenders = [
        p.name
        for p in (base / "treasury").rglob("*.py")
        if "migrations" not in p.parts and banned.search(p.read_text(encoding="utf-8"))
    ]
    assert not offenders, offenders
    assert not [
        p.name
        for p in (base / "accounting").rglob("*.py")
        if "apps.treasury" in p.read_text(encoding="utf-8")
    ]


# ── Permisos y pantallas ─────────────────────────────────────────────────────

SCREENS = (
    "accounts",
    "account_create",
    "movements",
    "movement_create",
    "transfers",
    "transfer_create",
    "concepts",
    "collection_rules",
    "balances",
    "statements",
    "statement_import",
    "reconcile",
)


def test_las_pantallas_abren_para_el_administrador(admin_client, caja, banco):
    add(caja, IN, 100)
    for name in SCREENS:
        resp = admin_client.get(reverse(f"treasury:{name}"))
        assert resp.status_code == 200, name
    page = admin_client.get(reverse("treasury:accounts")).content.decode()
    assert "Caja del local" in page and "$100,00" in page.replace("\xa0", "")


@pytest.mark.parametrize("role", [DEPOSITO, VENTAS, VENDEDOR])
def test_sin_permiso_las_pantallas_dan_403_y_no_hay_menu(client, users_by_role, role):
    client.force_login(users_by_role[role])
    for name in SCREENS:
        assert client.get(reverse(f"treasury:{name}")).status_code == 403, name
    assert "Cajas y bancos" not in client.get("/").content.decode()
    assert client.post(reverse("treasury:concepts"), {"name": "x"}).status_code == 403


def test_el_administrador_ve_tesoreria_en_el_menu(admin_client):
    html = admin_client.get("/").content.decode()
    assert "Cajas y bancos" in html and "Conciliación bancaria" in html


def user_with(make_user, *codenames):
    user = make_user(f"tes{len(codenames)}@test.local")
    user.user_permissions.add(
        *Permission.objects.filter(content_type__app_label="treasury", codename__in=codenames)
    )
    return user


def test_los_botones_dependen_del_permiso(client, make_user, caja):
    client.force_login(user_with(make_user, "view_movement"))
    html = client.get(reverse("treasury:accounts")).content.decode()
    assert "Nueva cuenta" not in html and "Nuevo movimiento" not in html
    assert "Transferir entre cuentas" not in html
    assert client.get(reverse("treasury:account_create")).status_code == 403
    assert client.get(reverse("treasury:movement_create")).status_code == 403
    assert client.get(reverse("treasury:transfer_create")).status_code == 403
    m = add(caja, IN, 10)
    assert client.get(reverse("treasury:movement_revert", args=[m.pk])).status_code == 403
    assert "Revertir" not in client.get(reverse("treasury:movements")).content.decode()
    client.force_login(user_with(make_user, "view_movement", "add_movement", "revert_movement"))
    html = client.get(reverse("treasury:movements")).content.decode()
    assert "Nuevo movimiento" in html and "Revertir" in html


def test_crear_cuenta_desde_la_pantalla(admin_client):
    resp = admin_client.post(
        reverse("treasury:account_create"),
        {
            "kind": "bank",
            "name": "Banco Provincia",
            "opening_balance": "1500.00",
            "opening_date": today().isoformat(),
        },
    )
    assert resp.status_code == 302
    acc = TreasuryAccount.objects.get(name="Banco Provincia")
    assert acc.is_active and acc.opening_balance == D("1500.00")
    assert AuditLog.objects.filter(action="treasury.account_created").exists()


def test_editar_cuenta_con_movimientos_no_cambia_el_saldo_inicial(admin_client, caja):
    add(caja, IN, 10)
    resp = admin_client.post(
        reverse("treasury:account_edit", args=[caja.pk]),
        {
            "kind": "cash",
            "name": "Caja principal",
            "opening_balance": "999",
            "opening_date": today().isoformat(),
            "is_active": "on",
        },
    )
    assert resp.status_code == 302
    caja.refresh_from_db()
    assert caja.name == "Caja principal" and caja.opening_balance == D("0")


def test_desactivar_cuenta_desde_la_pantalla_guarda_la_baja(admin_client, banco):
    resp = admin_client.post(
        reverse("treasury:account_edit", args=[banco.pk]),
        {
            "kind": "bank",
            "name": banco.name,
            "opening_balance": "0",
            "opening_date": banco.opening_date.isoformat(),
        },
    )
    assert resp.status_code == 302
    banco.refresh_from_db()
    assert not banco.is_active and banco.deactivated_on == today()


def test_cargar_un_movimiento_desde_la_pantalla(admin_client, caja):
    concept = Concept.objects.get(name="Gastos varios")
    resp = admin_client.post(
        reverse("treasury:movement_create"),
        {
            "account": caja.pk,
            "date": today().isoformat(),
            "direction": "out",
            "amount": "12000",
            "concept": concept.pk,
            "method": "cash",
            "description": "Flete",
        },
    )
    assert resp.status_code == 302
    m = Movement.objects.get()
    assert m.amount == D("12000") and m.direction == OUT and m.created_by is not None
    page = admin_client.get(reverse("treasury:movements") + f"?cuenta={caja.pk}").content.decode()
    assert "Flete" in page and "-$12.000,00" in page.replace("\xa0", "")


def test_un_error_de_regla_se_muestra_en_el_formulario_y_no_graba(admin_client, caja):
    resp = admin_client.post(
        reverse("treasury:movement_create"),
        {
            "account": caja.pk,
            "date": (today() + timedelta(days=3)).isoformat(),
            "direction": "in",
            "amount": "5",
        },
    )
    assert resp.status_code == 200 and "futura" in resp.content.decode() and not Movement.objects.exists()


def test_revertir_desde_la_pantalla_pide_motivo(admin_client, caja):
    m = add(caja, IN, 70)
    url = reverse("treasury:movement_revert", args=[m.pk])
    assert admin_client.post(url, {"reason": ""}).status_code == 200
    assert admin_client.post(url, {"reason": "Duplicado"}).status_code == 302
    assert services.balance(caja) == D("0")


def test_transferir_y_revertir_desde_la_pantalla(admin_client, caja, banco):
    add(caja, IN, 900)
    resp = admin_client.post(
        reverse("treasury:transfer_create"),
        {"from_account": caja.pk, "to_account": banco.pk, "date": today().isoformat(), "amount": "400"},
    )
    assert resp.status_code == 302 and services.balance(banco) == D("400")
    same = admin_client.post(
        reverse("treasury:transfer_create"),
        {"from_account": caja.pk, "to_account": caja.pk, "date": today().isoformat(), "amount": "1"},
    )
    assert same.status_code == 200 and "no puede ser igual" in same.content.decode()
    t = FundsTransfer.objects.get()
    revert = admin_client.post(reverse("treasury:transfer_revert", args=[t.pk]), {"reason": "Error"})
    assert revert.status_code == 302
    assert services.balance(banco) == D("0") and services.balance(caja) == D("900")


def test_exportar_movimientos_a_csv(admin_client, caja):
    add(caja, IN, 50000, description="Venta")
    add(caja, OUT, 12000, description="Flete")
    resp = admin_client.get(reverse("treasury:movements") + "?exportar=csv")
    text = resp.content.decode("utf-8-sig")
    assert resp["Content-Type"].startswith("text/csv") and "Fecha;Cuenta" in text
    assert "50000.00" in text and "12000.00" in text


def test_filtros_de_movimientos_y_saldo_acumulado(admin_client, caja, banco):
    add(caja, IN, 100, on=days_ago(3), description="uno")
    add(caja, OUT, 40, on=days_ago(2), description="dos")
    add(banco, IN, 7, description="tres")
    base = reverse("treasury:movements")
    page = admin_client.get(f"{base}?cuenta={caja.pk}").content.decode().replace("\xa0", "")
    assert "uno" in page and "dos" in page and "tres" not in page
    assert "$60,00" in page and "$100,00" in page  # saldo acumulado después de cada fila
    only_out = admin_client.get(f"{base}?cuenta={caja.pk}&tipo=out").content.decode()
    assert "dos" in only_out and "uno" not in only_out


def test_medios_de_cobro_desde_la_pantalla(admin_client, caja):
    url = reverse("treasury:collection_rules")
    admin_client.post(
        url, {"rule_cash": caja.pk, "rule_transfer": "", "rule_mercadopago": "", "rule_other": ""}
    )
    assert CollectionRule.objects.get(method="cash").account_id == caja.pk
    admin_client.post(url, {"rule_cash": ""})
    assert not CollectionRule.objects.get(method="cash").is_active
    assert AuditLog.objects.filter(action="treasury.collection_rules_changed").count() == 2


def test_conceptos_desde_la_pantalla(admin_client):
    url = reverse("treasury:concepts")
    assert admin_client.post(url, {"name": "Seguro"}).status_code == 302
    concept = Concept.objects.get(name="Seguro")
    admin_client.post(url, {"toggle": concept.pk})
    concept.refresh_from_db()
    assert not concept.is_active
    system = Concept.objects.get(code="payment")
    assert admin_client.post(url, {"toggle": system.pk}).status_code == 404


def test_saldos_de_liquidez_en_pantalla(admin_client, caja):
    add(caja, IN, 1000, on=days_ago(2))
    url = reverse("treasury:balances") + f"?desde={days_ago(5).isoformat()}&hasta={today().isoformat()}"
    page = admin_client.get(url)
    assert page.status_code == 200 and "Caja del local" in page.content.decode()


def test_importar_extracto_en_dos_pasos_desde_la_pantalla(admin_client, banco):
    url = reverse("treasury:statement_import")
    good = SimpleUploadedFile("dic.csv", fix_dates(CSV).encode(), content_type="text/csv")
    review = admin_client.post(url, {"account": banco.pk, "file": good})
    html = review.content.decode()
    assert review.status_code == 200 and "todas OK" in html and not StatementLine.objects.exists()
    data = {"account": banco.pk, "csv_text": fix_dates(CSV), "file_name": "dic.csv", "confirm": "1"}
    assert admin_client.post(url, data).status_code == 302 and StatementLine.objects.count() == 3
    again = admin_client.post(url, data, follow=True)
    assert "omitimos 3" in again.content.decode() and StatementLine.objects.count() == 3


def test_extracto_con_errores_muestra_ok_y_error_por_fila_y_no_ofrece_importar(admin_client, banco):
    url = reverse("treasury:statement_import")
    bad = SimpleUploadedFile("mal.csv", (fix_dates(CSV) + "xx;Algo;1;\n").encode(), content_type="text/csv")
    html = admin_client.post(url, {"account": banco.pk, "file": bad}).content.decode()
    assert "ERROR" in html and "OK" in html and "1 con error" in html and 'name="confirm"' not in html
    forced = admin_client.post(
        url, {"account": banco.pk, "csv_text": fix_dates(CSV) + "xx;Algo;1;\n", "confirm": "1"}
    )
    assert forced.status_code == 200 and not StatementLine.objects.exists()


def test_la_cuenta_de_caja_no_admite_extracto(admin_client, caja):
    page = admin_client.post(
        reverse("treasury:statement_import"),
        {"account": caja.pk, "file": SimpleUploadedFile("a.csv", fix_dates(CSV).encode())},
    )
    assert page.status_code == 200 and not StatementLine.objects.exists()


def test_conciliar_desde_la_pantalla(admin_client, banco, admin):
    lines = load_statement(banco, admin)
    mov = add(banco, IN, "15000.50", on=days_ago(6), description="Cobro transferencia")
    url = reverse("treasury:reconcile")
    page = admin_client.get(f"{url}?cuenta={banco.pk}").content.decode()
    assert "Cobro transferencia" in page and "Transferencia recibida" in page
    tr = lines["TR-1"]
    admin_client.post(url, {"cuenta": banco.pk, "action": "match", "line": tr.pk, "movement": mov.pk})
    assert StatementLine.objects.get(pk=tr.pk).movement_id == mov.pk
    admin_client.post(url, {"cuenta": banco.pk, "action": "unmatch", "line": tr.pk})
    assert StatementLine.objects.get(pk=tr.pk).movement_id is None
    admin_client.post(url, {"cuenta": banco.pk, "action": "auto"})
    assert StatementLine.objects.get(pk=tr.pk).movement_id == mov.pk
    concept = Concept.objects.get(name="Comisiones bancarias")
    fee = lines["Comisión de mantenimiento"]
    admin_client.post(url, {"cuenta": banco.pk, "action": "create", "line": fee.pk, "concept": concept.pk})
    assert StatementLine.objects.get(pk=fee.pk).movement_id is not None


def test_conciliar_con_error_avisa_y_no_rompe(admin_client, banco, admin):
    lines = load_statement(banco, admin)
    mov = add(banco, IN, 1, on=days_ago(6))
    resp = admin_client.post(
        reverse("treasury:reconcile"),
        {"cuenta": banco.pk, "action": "match", "line": lines["TR-1"].pk, "movement": mov.pk},
        follow=True,
    )
    assert "El importe no coincide" in resp.content.decode()


def test_importar_y_conciliar_piden_su_permiso(client, make_user, banco):
    client.force_login(user_with(make_user, "view_movement", "view_statementline"))
    assert client.get(reverse("treasury:statements")).status_code == 200
    assert client.get(reverse("treasury:statement_import")).status_code == 403
    assert client.get(reverse("treasury:reconcile")).status_code == 403
    assert "Importar extracto" not in client.get(reverse("treasury:statements")).content.decode()


def test_los_permisos_nuevos_son_del_administrador(users_by_role):
    admin_user = users_by_role[ADMIN]
    for code in (
        "view_movement",
        "add_movement",
        "revert_movement",
        "add_fundstransfer",
        "manage_accounts",
        "view_statementline",
        "import_statement",
        "reconcile_statement",
    ):
        assert admin_user.has_perm(f"treasury.{code}"), code
        for role in (DEPOSITO, VENTAS, VENDEDOR):
            assert not users_by_role[role].has_perm(f"treasury.{code}"), (role, code)


def test_semilla_de_conceptos_y_aviso():
    assert Concept.objects.filter(code__in=["payment", "transfer", "reversal"]).count() == 3
    assert Concept.objects.filter(name="Impuesto a los débitos y créditos").exists()
    assert AlertType.objects.filter(code="treasury.collection_failed").exists()


# ── Revisión en el navegador (pantallas) ─────────────────────────────────────


def test_importes_con_formato_argentino_aun_con_navegador_en_es_generico(admin_client, caja):
    """Un navegador en «es» (no «es-AR») no tiene que cambiar los puntos de miles por espacios."""
    services.record_movement(caja, date=today(), direction=IN, amount=D("1234567.5"), description="Venta")
    page = admin_client.get(reverse("treasury:accounts"), headers={"accept-language": "es"}).content.decode()
    assert "$1.234.567,50" in page


def test_filtro_money_muestra_los_negativos_con_el_signo_adelante():
    from apps.core.templatetags.ui import money

    assert money(D("1234.5")) == "$1.234,50"
    assert money(D("-85.3")) == "-$85,30"
    assert money(None) == ""


def test_movimientos_de_una_cuenta_cierran_con_la_fila_de_saldo_inicial(admin_client, caja):
    caja.opening_balance = D("5000")
    caja.save()
    services.record_movement(caja, date=today(), direction=OUT, amount=D("200"), description="Flete")
    url = reverse("treasury:movements")
    page = admin_client.get(f"{url}?cuenta={caja.pk}").content.decode()
    assert "Saldo inicial" in page and "$5.000,00" in page and "$4.800,00" in page
    assert "Saldo inicial" not in admin_client.get(f"{url}?cuenta={caja.pk}&q=Flete").content.decode()


def test_importe_negativo_o_cero_se_rechaza_con_mensaje_claro(admin_client, caja):
    base = {"account": caja.pk, "date": today().isoformat(), "direction": "in"}
    for bad in ("-5", "0", ""):
        resp = admin_client.post(reverse("treasury:movement_create"), {**base, "amount": bad})
        assert resp.status_code == 200
        text = resp.content.decode()
        assert "El importe tiene que ser mayor a 0." in text or "Ingresá el importe." in text
    assert not Movement.objects.exists()


def test_reversion_muestra_el_movimiento_con_importe_formateado(admin_client, caja):
    m = services.record_movement(caja, date=today(), direction=OUT, amount=D("12500.5"), description="Flete")
    page = admin_client.get(reverse("treasury:movement_revert", args=[m.pk])).content.decode()
    assert "Egreso de $12.500,50 en Caja del local" in page


def test_movimiento_conciliado_no_ofrece_revertir_y_se_marca(admin_client, banco):
    m = services.record_movement(banco, date=today(), direction=OUT, amount=D("100"), description="Comisión")
    stmt = statements.import_statement(
        banco, f"Fecha,Concepto,Importe\n{today():%d/%m/%Y},Comisión,-100\n", file_name="x.csv", user=None
    )
    statements.reconcile(stmt.lines.get(), m, user=None)
    page = admin_client.get(reverse("treasury:movements")).content.decode()
    assert "Conciliado" in page and reverse("treasury:movement_revert", args=[m.pk]) not in page


def test_importar_sin_archivo_marca_el_campo(admin_client, banco):
    resp = admin_client.post(reverse("treasury:statement_import"), {"account": banco.pk})
    assert resp.status_code == 200
    assert "Elegí el archivo CSV del extracto." in resp.content.decode()


def test_saldos_con_desde_posterior_a_hasta_da_vuelta_las_fechas_y_avisa(admin_client, caja):
    resp = admin_client.get(reverse("treasury:balances"), {"desde": "2026-12-20", "hasta": "2026-12-01"})
    assert resp.status_code == 200
    assert "Dimos vuelta las fechas" in resp.content.decode()
    assert "Dimos vuelta" not in admin_client.get(reverse("treasury:balances")).content.decode()


def test_activar_y_desactivar_un_concepto_avisa(admin_client):
    concept = Concept.objects.create(name="Gastos de prueba")
    resp = admin_client.post(reverse("treasury:concepts"), {"toggle": concept.pk}, follow=True)
    assert "Desactivamos el concepto «Gastos de prueba»." in resp.content.decode()
