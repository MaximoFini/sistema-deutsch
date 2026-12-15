"""Buscador global del panel (M10-05, DDEV-74).

Busca por número/referencia de pedido, nombre o CUIT de comprador o cliente mayorista, SKU y nombre de
producto, y texto de preguntas de Mercado Libre. Cada grupo se consulta SOLO si el usuario tiene el
permiso de esa pantalla: nunca devuelve algo que el rol no puede ver.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from django.db.models import Q
from django.urls import reverse
from django.utils import formats, timezone

MIN_LENGTH = 2
PER_GROUP = 5


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", text).strip().lower()


def digits(text: str) -> str:
    return re.sub(r"\D", "", text or "")


@dataclass
class Result:
    title: str
    url: str
    meta: str = ""


@dataclass
class ResultGroup:
    key: str
    label: str
    results: list[Result] = field(default_factory=list)


def _orders(q: str, limit: int) -> list[Result]:
    from apps.sales import states
    from apps.sales.models import SalesDocument

    cond = (
        Q(channel_reference__icontains=q)
        | Q(customer__legal_name__icontains=q)
        | Q(customer__trade_name__icontains=q)
        | Q(customer__email__icontains=q)
    )
    num = digits(q)
    if num and num == q.strip().lstrip("#"):
        cond |= Q(pk=int(num[:12]))
        if len(num) >= 7:
            cond |= Q(customer__tax_id__contains=num)
    qs = (
        SalesDocument.objects.filter(doc_type=SalesDocument.DocType.ORDER)
        .filter(cond)
        .select_related("channel", "customer")
        .order_by("-issued_at")[:limit]
    )
    out = []
    for doc in qs:
        ref = doc.channel_reference or f"#{doc.pk}"
        when = formats.date_format(timezone.localtime(doc.issued_at), "SHORT_DATE_FORMAT")
        parts = [
            str(doc.customer) if doc.customer_id else "",
            doc.channel.name,
            states.label(doc.status) + (" (histórico)" if doc.is_historical else ""),
            when,
        ]
        out.append(
            Result(f"Pedido {ref}", reverse("sales:detail", args=[doc.pk]), " · ".join(p for p in parts if p))
        )
    return out


def _customers(q: str, limit: int) -> list[Result]:
    from apps.wholesale import accounts
    from apps.wholesale.models import CustomerAccount

    cond = (
        Q(customer__legal_name__icontains=q)
        | Q(customer__trade_name__icontains=q)
        | Q(registration__legal_name__icontains=q)
        | Q(registration__trade_name__icontains=q)
    )
    cuit = accounts.normalize_cuit(q)
    if cuit and len(cuit) >= 4:
        cond |= Q(cuit__contains=cuit)
    qs = CustomerAccount.objects.filter(cond).select_related("customer").order_by("-created_at")[:limit]
    out = []
    for acc in qs:
        name = str(acc.customer) if acc.customer_id else (acc.cuit or f"Cuenta {acc.pk}")
        meta = " · ".join(p for p in (f"CUIT {acc.cuit}" if acc.cuit else "", acc.get_status_display()) if p)
        out.append(Result(name, reverse("wholesale_customers:detail", args=[acc.pk]), meta))
    return out


def _products(q: str, limit: int) -> list[Result]:
    from apps.catalog.models import Variant

    qs = (
        Variant.objects.filter(Q(sku__icontains=q)
            | Q(product__name__icontains=q)
            | Q(barcode=q)
            | Q(label_code__code__iexact=q)
        )
        .select_related("product")
        .order_by("-is_active", "product__name", "sku")[:limit]
    )
    out = []
    for v in qs:
        attrs = " ".join(str(a) for a in (v.attributes or {}).values() if a)
        title = v.product.name + (f" · {attrs}" if attrs else "")
        meta = f"SKU {v.sku}" + ("" if v.is_active else " · inactiva")
        out.append(Result(title, reverse("catalog:detail", args=[v.pk]), meta))
    return out


def _questions(q: str, limit: int) -> list[Result]:
    from apps.conversations.models import Question

    qs = Question.objects.filter(Q(text__icontains=q) | Q(asker_nickname__icontains=q)).order_by(
        "-asked_at", "-pk"
    )[:limit]
    out = []
    for question in qs:
        text = question.text if len(question.text) <= 80 else question.text[:77] + "…"
        meta = " · ".join(p for p in (question.asker_nickname, question.get_status_display()) if p)
        out.append(Result(text, reverse("ml:question_detail", args=[question.pk]), meta))
    return out


# (clave, etiqueta, permiso que pide la pantalla de destino, función)
SOURCES = (
    ("orders", "Pedidos", "sales.view_salesdocument", _orders),
    ("customers", "Clientes mayoristas", "wholesale.view_customeraccount", _customers),
    ("products", "Productos", "catalog.view_variant", _products),
    ("questions", "Preguntas de Mercado Libre", "conversations.view_question", _questions),
)


def search(user, query: str, nav=None, limit: int = PER_GROUP) -> list[ResultGroup]:
    q = (query or "").strip()[:100]
    if len(q) < MIN_LENGTH:
        return []
    groups = []
    if nav is not None:
        screens = [Result(i.label, i.url, "Ir a la pantalla") for i in nav.shortcuts(q, limit=3)]
        if screens:
            groups.append(ResultGroup("screens", "Pantallas", screens))
    for key, label, perm, fn in SOURCES:
        if user.has_perm(perm):
            results = fn(q, limit)
            if results:
                groups.append(ResultGroup(key, label, results))
    return groups
