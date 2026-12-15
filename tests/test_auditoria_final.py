"""Auditoría final (2026-12-15): casos borde que rompían pantallas con error 500."""

import pytest
from django.urls import reverse

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(
    "name",
    ["catalog:list", "customers:list", "purchasing:supplier_list", "accounting:ledger", "sales:quote_list"],
)
def test_search_with_null_byte_does_not_break(admin_client, name):
    try:
        url = reverse(name)
    except Exception:  # pragma: no cover - nombre de URL que cambió
        pytest.skip(f"sin url {name}")
    assert admin_client.get(url, {"q": "ab\x00cd"}).status_code == 200


@pytest.mark.parametrize("value", ["basura", "2020-99-99", "9999-12-31", ""])
def test_ledger_ignores_invalid_dates(admin_client, value):
    url = reverse("accounting:ledger")
    assert admin_client.get(url, {"desde": value, "hasta": value}).status_code == 200


def test_customer_list_ignores_non_numeric_seller(admin_client):
    assert admin_client.get(reverse("customers:list"), {"vendedor": "abc"}).status_code == 200
    assert admin_client.get(reverse("customers:list"), {"vendedor": "²"}).status_code == 200
