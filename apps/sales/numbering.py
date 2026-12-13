"""Numeración interna sin colisiones: una secuencia de Postgres por tipo de documento.

Las secuencias se crean en la migración 0002 de `sales`.
"""

from django.db import connection

SEQUENCES = {
    "order": "sales_number_order_seq",
    "return": "sales_number_return_seq",
    "invoice": "sales_number_invoice_seq",
    "credit_note": "sales_number_credit_note_seq",
    "debit_note": "sales_number_debit_note_seq",
}


def next_number(doc_type: str) -> int:
    with connection.cursor() as cursor:
        cursor.execute("SELECT nextval(%s)", [SEQUENCES[doc_type]])
        return cursor.fetchone()[0]


def next_counter(key: str) -> int:
    """Siguiente número de un numerador con nombre (RC-04: presupuestos y remitos por punto de venta).

    Bloquea la fila del numerador hasta el final de la transacción: dos pedidos en paralelo no repiten
    número. Hay que llamarlo dentro de la transacción que crea el documento (si ésta se deshace, el
    número vuelve a quedar libre y no se generan huecos).
    """
    from django.db import transaction

    from .models import DocumentCounter

    with transaction.atomic():
        DocumentCounter.objects.get_or_create(key=key)
        counter = DocumentCounter.objects.select_for_update().get(key=key)
        counter.last += 1
        counter.save(update_fields=["last"])
        return counter.last
