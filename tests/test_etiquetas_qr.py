"""Etiquetas QR: códigos por variante, etiqueta PDF, pantallas y escaneo."""

import io

import pytest
from django.urls import reverse
from pypdf import PdfReader

from apps.accounts.roles import ADMIN, DEPOSITO, VENDEDOR, VENTAS
from apps.audit.models import AuditLog
from apps.catalog.models import Product, Variant
from apps.labeling import codes, pdf
from apps.labeling.models import LabelSize, PlacementRule, VariantCode

pytestmark = pytest.mark.django_db


def make_variant(sku="T-1", name="Toalla secado rapido", attrs=None, category="Indumentaria", active=True):
    product = Product.objects.create(name=name, category=category)
    return Variant.objects.create(product=product, sku=sku, attributes=attrs or {}, is_active=active)


def pdf_text(content: bytes) -> list[str]:
    return [p.extract_text() for p in PdfReader(io.BytesIO(content)).pages]


# --- T1 / T2: códigos -------------------------------------------------------------------------


def test_variante_activa_recibe_codigo_al_crearse():
    v = make_variant()
    assert v.label_code.code == "DEU-" + f"{v.label_code.pk:06d}"
    assert len(v.label_code.code) == 10


def test_variante_inactiva_no_recibe_codigo_hasta_reactivarse():
    v = make_variant(active=False)
    assert not VariantCode.objects.filter(variant=v).exists()
    v.is_active = True
    v.save()
    assert VariantCode.objects.filter(variant=v).exists()


def test_asignar_es_idempotente_y_no_cambia_el_codigo():
    v = make_variant()
    code = v.label_code.code
    row, created = codes.assign_code(v)
    assert created is False and row.code == code
    assert codes.assign_missing() == (0, 1)
    assert VariantCode.objects.count() == 1


def test_cambiar_el_sku_no_cambia_el_codigo():
    v = make_variant()
    code = v.label_code.code
    v.sku = "OTRO-SKU"
    v.save()
    assert VariantCode.objects.get(variant=v).code == code


def test_el_numero_no_se_reutiliza_al_desactivar():
    a = make_variant(sku="A")
    first = a.label_code.code
    a.is_active = False
    a.save()
    b = make_variant(sku="B", name="Otra")
    assert b.label_code.code != first


def test_generar_codigos_comando_sin_repetir():
    VariantCode.objects.all().delete()
    for i in range(3):
        make_variant(sku=f"X-{i}", name=f"P{i}")
    VariantCode.objects.all().delete()
    assert codes.assign_missing() == (3, 0)
    assert codes.assign_missing() == (0, 3)
    assert len({r.code for r in VariantCode.objects.all()}) == 3


def test_buscar_normaliza_lo_escaneado():
    v = make_variant()
    assert codes.find(f"  {v.label_code.code.lower()}\n") == v.label_code
    assert codes.find("DEU-999999") is None
    assert codes.find("") is None


def test_un_codigo_no_se_puede_borrar():
    from django.db.models import ProtectedError

    v = make_variant()
    with pytest.raises(ProtectedError):
        v.delete()


def test_hay_un_solo_tamano_por_defecto_y_viene_sembrado():
    default = LabelSize.objects.get(is_default=True)
    assert (default.width_mm, default.height_mm) == (60, 40)
    assert PlacementRule.objects.filter(category="Gorras").exists()


# --- T4: etiqueta PDF -------------------------------------------------------------------------


def test_etiqueta_tiene_nombre_atributos_sku_codigo_y_franja():
    v = make_variant(
        sku="437-L", name="Remera algodón natación Swim", attrs={"Talle": "L", "Color": "Celeste"}
    )
    size = LabelSize.objects.get(is_default=True)
    content = pdf.build_labels_pdf([v.label_code], size)
    reader = PdfReader(io.BytesIO(content))
    assert len(reader.pages) == 1
    text = pdf_text(content)[0]
    assert "Remera algodón natación Swim" in text.replace("\n", " ")
    assert "Talle: L · Color: Celeste" in text
    assert "SKU 437-L" in text
    assert v.label_code.code in text
    assert "Pegar en:" in text
    assert "Lugar: Bolsa, esquina inferior derecha" in text  # Indumentaria, sembrado
    box = reader.pages[0].mediabox
    assert round(float(box.width) / 72 * 25.4) == 60 and round(float(box.height) / 72 * 25.4) == 40


def test_categoria_sin_lugar_deja_solo_producto_y_variante():
    v = make_variant(name="Cosa rara", category="Sin regla", attrs={"Color": "Azul"})
    text = pdf_text(pdf.build_labels_pdf([v.label_code], LabelSize.objects.get(is_default=True)))[0]
    assert "Pegar en:" in text and "Lugar:" not in text


def test_producto_sin_variantes_no_lleva_linea_de_atributos():
    v = make_variant(name="Colchoneta unica")
    text = pdf_text(pdf.build_labels_pdf([v.label_code], LabelSize.objects.get(is_default=True)))[0]
    assert "Talle:" not in text and "Color:" not in text


def test_pdf_ordenado_por_categoria_producto_y_variante():
    b = make_variant(sku="B-1", name="Zeta", category="Gorras")
    a2 = make_variant(sku="A-2", name="Alfa", category="Gorras")
    a1 = Variant.objects.create(product=a2.product, sku="A-1", attributes={"Talle": "S"})
    c = make_variant(sku="C-1", name="Beta", category="Antiparras")
    rows = [b.label_code, a2.label_code, a1.label_code, c.label_code]
    pages = pdf_text(pdf.build_labels_pdf(rows, LabelSize.objects.get(is_default=True)))
    order = [next(r for r in rows if r.code in p).variant.sku for p in pages]
    assert order == ["C-1", "A-1", "A-2", "B-1"]


def test_nombre_largo_entra_sin_perder_el_final_ni_la_variante():
    width = 28 * 2.8346
    lines, size, cut = pdf.fit_name("Gorra de silicona natación Argentina Deutsch Blanco/dorado", width)
    assert not cut and len(lines) <= 3 and lines[-1].endswith("dorado")
    lines, size, cut = pdf.fit_name("Remera algodón natación Deutsch Swim and Chill Celeste", width)
    assert len(lines) <= 2 or size == 6
    huge = "Traje de baño competición Mujer Taupoc White Edición Limitada Especial " * 3
    lines, size, cut = pdf.fit_name(huge, width)
    assert cut and len(lines) == 3 and lines[-1].endswith("...")
    v = make_variant(name=huge, attrs={"Talle": "XS/24"})
    text = pdf_text(pdf.build_labels_pdf([v.label_code], LabelSize.objects.get(is_default=True)))[0]
    assert "Talle: XS/24" in text and "..." in text


def test_el_qr_contiene_el_codigo_y_es_legible():
    matrix = pdf.qr_matrix("DEU-000123")
    n = len(matrix)
    assert n == 21 and all(len(r) == n for r in matrix)
    assert all(matrix[0][:7]) and all(matrix[6][:7])  # buscador de posición arriba a la izquierda
    other = pdf.qr_matrix("DEU-000124")
    assert matrix != other


def test_tamano_distinto_conserva_el_contenido():
    v = make_variant(attrs={"Talle": "M"})
    small = LabelSize.objects.create(name="50 x 30 mm", width_mm=50, height_mm=30)
    t60 = pdf_text(pdf.build_labels_pdf([v.label_code], LabelSize.objects.get(is_default=True)))[0]
    t50 = pdf_text(pdf.build_labels_pdf([v.label_code], small))[0]
    assert t60 == t50


def test_caracteres_fuera_de_winansi_se_reemplazan():
    assert pdf._ascii("Gorra 日本 ñandú") == "Gorra ?? ñandú"


# --- T3 / T6-T9: pantallas, permisos y escaneo ------------------------------------------------


def test_permisos_de_las_pantallas(client, users_by_role):
    make_variant()
    expectations = {
        "labeling:list": {ADMIN, DEPOSITO},
        "labeling:scan": {ADMIN, DEPOSITO},
        "labeling:settings": {ADMIN},
    }
    for url_name, allowed in expectations.items():
        for role, user in users_by_role.items():
            client.force_login(user)
            status = client.get(reverse(url_name)).status_code
            assert status == (200 if role in allowed else 403), f"{role} en {url_name}: {status}"


def test_solo_el_administrador_genera_codigos(client, users_by_role):
    make_variant()
    VariantCode.objects.all().delete()
    client.force_login(users_by_role[DEPOSITO])
    assert client.post(reverse("labeling:generate")).status_code == 403
    assert VariantCode.objects.count() == 0
    client.force_login(users_by_role[ADMIN])
    assert client.post(reverse("labeling:generate")).status_code == 302
    assert VariantCode.objects.count() == 1
    assert AuditLog.objects.filter(action="labeling.codes_generated").count() == 1


def test_lista_con_filtros_y_avance(admin_client):
    a = make_variant(sku="A-1", name="Gorra uno", category="Gorras")
    b = make_variant(sku="B-1", name="Anteojo dos", category="Antiparras")
    codes_a = a.label_code
    codes_a.printed_at = codes_a.verified_at = __import__("django").utils.timezone.now()
    codes_a.save()
    page = admin_client.get(reverse("labeling:list"))
    assert page.status_code == 200
    assert page.context["progress"] == {"total": 2, "verified": 1, "printed": 1, "missing": 0}
    assert len(page.context["rows"]) == 2
    by_cat = admin_client.get(reverse("labeling:list"), {"categoria": "Gorras"})
    assert [r.variant.sku for r in by_cat.context["rows"]] == ["A-1"]
    pending = admin_client.get(reverse("labeling:list"), {"estado": "pending"})
    assert [r.variant.sku for r in pending.context["rows"]] == [b.sku]
    by_text = admin_client.get(reverse("labeling:list"), {"q": b.label_code.code})
    assert [r.variant.sku for r in by_text.context["rows"]] == ["B-1"]


def test_lista_con_variante_sin_foto_no_falla(admin_client):
    make_variant()
    assert admin_client.get(reverse("labeling:list")).status_code == 200


def test_la_lista_no_hace_consultas_por_fila(admin_client, django_assert_max_num_queries):
    for i in range(12):
        make_variant(sku=f"Q-{i}", name=f"Producto {i}")
    with django_assert_max_num_queries(20):
        admin_client.get(reverse("labeling:list"))


def test_imprimir_marca_registra_y_audita(admin_client, admin_user):
    v = make_variant(attrs={"Talle": "M"})
    response = admin_client.post(reverse("labeling:pdf"), {"ids": [v.label_code.pk]})
    assert response.status_code == 200 and response["Content-Type"] == "application/pdf"
    row = VariantCode.objects.get(pk=v.label_code.pk)
    assert row.printed_at and row.printed_by == admin_user and row.print_count == 1
    assert row.prints.count() == 1
    assert AuditLog.objects.filter(action="labeling.labels_printed").exists()
    admin_client.post(reverse("labeling:pdf"), {"ids": [row.pk]})
    row.refresh_from_db()
    assert row.print_count == 2 and row.prints.count() == 2


def test_imprimir_solo_pendientes_deja_afuera_las_verificadas(admin_client):
    a = make_variant(sku="A-1", name="Alfa")
    b = make_variant(sku="B-1", name="Beta")
    VariantCode.objects.filter(pk=a.label_code.pk).update(
        verified_at=__import__("django").utils.timezone.now()
    )
    response = admin_client.post(reverse("labeling:pdf"), {"pendientes": "1"})
    text = " ".join(pdf_text(response.content))
    assert b.label_code.code in text and a.label_code.code not in text


def test_imprimir_seleccion_vacia_no_genera_pdf(admin_client):
    response = admin_client.post(reverse("labeling:pdf"), {"categoria": "No existe"})
    assert response.status_code == 302


def test_reimprimir_conserva_el_codigo_y_la_verificacion(admin_client):
    v = make_variant()
    VariantCode.objects.filter(pk=v.label_code.pk).update(
        verified_at=__import__("django").utils.timezone.now()
    )
    code = v.label_code.code
    response = admin_client.post(reverse("labeling:reprint", args=[v.label_code.pk]), {"reason": "dañada"})
    assert response.status_code == 200
    row = VariantCode.objects.get(pk=v.label_code.pk)
    assert row.code == code and row.verified_at is not None
    assert row.prints.get().reason == "dañada"


def test_las_inactivas_no_se_imprimen(admin_client):
    v = make_variant()
    Variant.objects.filter(pk=v.pk).update(is_active=False)
    response = admin_client.post(reverse("labeling:reprint", args=[v.label_code.pk]))
    assert response.status_code == 404


def test_ajustes_tamano_y_lugar(admin_client):
    admin_client.post(
        reverse("labeling:settings"), {"op": "add_size", "name": "50 x 30", "width": "50", "height": "30"}
    )
    size = LabelSize.objects.get(width_mm=50)
    admin_client.post(reverse("labeling:settings"), {"op": "default", "id": size.pk})
    assert LabelSize.objects.get(is_default=True) == size
    assert LabelSize.objects.filter(is_default=True).count() == 1
    admin_client.post(reverse("labeling:settings"), {"op": "add_size", "width": "5", "height": "5"})
    assert not LabelSize.objects.filter(width_mm=5).exists()
    admin_client.post(
        reverse("labeling:settings"), {"op": "placement", "category": "Gorras", "text": "Frente de la caja"}
    )
    assert PlacementRule.objects.get(category="Gorras").text == "Frente de la caja"
    admin_client.post(reverse("labeling:settings"), {"op": "placement", "category": "Gorras", "text": ""})
    assert not PlacementRule.objects.filter(category="Gorras").exists()


# --- T9: API de escaneo -----------------------------------------------------------------------


def test_resolver_devuelve_el_producto(admin_client):
    v = make_variant(sku="437-L", name="Remera", attrs={"Talle": "L"})
    data = admin_client.get(reverse("labeling:resolve"), {"code": v.label_code.code.lower()}).json()
    assert data["found"] and data["sku"] == "437-L" and data["attributes"] == "Talle: L"
    assert data["state"] == "pending" and data["active"] is True


def test_resolver_codigo_inexistente(admin_client):
    response = admin_client.get(reverse("labeling:resolve"), {"code": "DEU-999999"})
    assert response.status_code == 404 and response.json() == {"found": False}


def test_verificar_marca_una_vez_y_audita(admin_client, admin_user):
    v = make_variant()
    url = reverse("labeling:verify")
    first = admin_client.post(url, {"code": v.label_code.code}).json()
    assert first["newly_verified"] is True and first["progress"]["verified"] == 1
    second = admin_client.post(url, {"code": v.label_code.code}).json()
    assert second["newly_verified"] is False
    assert AuditLog.objects.filter(action="labeling.variant_verified").count() == 1
    assert VariantCode.objects.get(pk=v.label_code.pk).verified_by == admin_user


def test_verificar_acepta_json(admin_client):
    v = make_variant()
    response = admin_client.post(
        reverse("labeling:verify"), data={"code": v.label_code.code}, content_type="application/json"
    )
    assert response.json()["newly_verified"] is True


def test_verificar_variante_inactiva_no_marca(admin_client):
    v = make_variant()
    Variant.objects.filter(pk=v.pk).update(is_active=False)
    response = admin_client.post(reverse("labeling:verify"), {"code": v.label_code.code})
    assert response.status_code == 409
    assert VariantCode.objects.get(pk=v.label_code.pk).verified_at is None


def test_verificar_codigo_inexistente_no_marca_nada(admin_client):
    make_variant()
    assert admin_client.post(reverse("labeling:verify"), {"code": "DEU-999999"}).status_code == 404
    assert not VariantCode.objects.filter(verified_at__isnull=False).exists()


def test_api_requiere_permiso(client, users_by_role):
    v = make_variant()
    client.force_login(users_by_role[VENTAS])
    assert client.get(reverse("labeling:resolve"), {"code": v.label_code.code}).status_code == 403
    assert client.post(reverse("labeling:verify"), {"code": v.label_code.code}).status_code == 403


# --- T11: búsqueda, calidad y no mezcla con los canales ---------------------------------------


def test_el_menu_muestra_etiquetas_a_deposito_y_no_a_ventas(client, users_by_role):
    client.force_login(users_by_role[DEPOSITO])
    assert reverse("labeling:list") in client.get(reverse("catalog:list")).content.decode()
    client.force_login(users_by_role[VENDEDOR])
    assert reverse("labeling:list") not in client.get(reverse("catalog:list")).content.decode()


def test_el_codigo_de_etiqueta_no_pisa_ni_se_mezcla_con_barcode():
    v = make_variant()
    code = v.label_code.code
    Variant.objects.filter(pk=v.pk).update(barcode="7790000000011")
    v.refresh_from_db()
    assert v.barcode == "7790000000011" and v.label_code.code == code


def test_ningun_adaptador_de_canal_lee_el_codigo_de_etiqueta():
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent / "apps" / "integrations"
    offenders = [
        str(p)
        for p in root.rglob("*.py")
        if "label_code" in p.read_text(encoding="utf-8") or "apps.labeling" in p.read_text(encoding="utf-8")
    ]
    assert offenders == []


# --- T13: auditoría del módulo ----------------------------------------------------------------


def test_imprimir_las_marcadas_sin_marcar_nada_no_imprime_todo(admin_client):
    v = make_variant()
    response = admin_client.post(reverse("labeling:pdf"), {"pendientes": "0"})
    assert response.status_code == 302
    assert VariantCode.objects.get(pk=v.label_code.pk).printed_at is None
    assert not AuditLog.objects.filter(action="labeling.labels_printed").exists()


def test_ids_y_tamano_con_digitos_raros_no_rompen(admin_client):
    v = make_variant()
    response = admin_client.post(reverse("labeling:pdf"), {"ids": ["²", str(v.label_code.pk)], "size": "²"})
    assert response.status_code == 200 and response["Content-Type"] == "application/pdf"
    only_odd = admin_client.post(reverse("labeling:pdf"), {"ids": ["²", "٣"]})
    assert only_odd.status_code == 302


def test_el_limite_de_etiquetas_tambien_vale_para_las_marcadas(admin_client, monkeypatch):
    rows = [make_variant(sku=f"L-{i}", name=f"Producto {i}").label_code.pk for i in range(3)]
    monkeypatch.setattr("apps.labeling.services.PDF_LIMIT", 2)
    response = admin_client.post(reverse("labeling:pdf"), {"ids": rows})
    assert response.status_code == 302
    assert not VariantCode.objects.filter(printed_at__isnull=False).exists()


def test_sin_ningun_tamano_cargado_avisa_en_vez_de_fallar(admin_client):
    v = make_variant()
    LabelSize.objects.all().delete()
    pdf_resp = admin_client.post(reverse("labeling:pdf"), {"ids": [v.label_code.pk]})
    reprint = admin_client.post(reverse("labeling:reprint", args=[v.label_code.pk]))
    assert pdf_resp.status_code == 302 and reprint.status_code == 302
    assert VariantCode.objects.get(pk=v.label_code.pk).printed_at is None


def test_verificar_con_un_codigo_que_no_es_texto_no_falla(admin_client):
    make_variant()
    url = reverse("labeling:verify")
    for body in ({"code": 123}, {"code": None}, {"code": ["DEU-000001"]}, [1, 2], "texto"):
        response = admin_client.post(url, data=body, content_type="application/json")
        assert response.status_code == 404, body
    assert not VariantCode.objects.filter(verified_at__isnull=False).exists()


def test_normalizar_acepta_cualquier_cosa():
    assert codes.normalize(None) == "" and codes.normalize(5) == "" and codes.normalize([]) == ""
    assert codes.normalize("  deu-000007\n") == "DEU-000007"
    assert codes.find(None) is None and codes.find(7) is None


def test_ajustes_con_datos_invalidos_no_rompen(admin_client):
    url = reverse("labeling:settings")
    assert admin_client.post(url, {"op": "default", "id": "abc"}).status_code == 404
    assert admin_client.post(url, {"op": "default", "id": "²"}).status_code == 404
    assert admin_client.post(url, {"op": "default"}).status_code == 404
    admin_client.post(url, {"op": "placement", "category": "x" * 200, "text": "Frente"})
    assert PlacementRule.objects.get(category="x" * 150).text == "Frente"
    admin_client.post(url, {"op": "add_size", "width": "abc", "height": "30"})
    assert LabelSize.objects.count() == 1
    assert LabelSize.objects.get(is_default=True).width_mm == 60


def test_atributos_que_no_son_un_diccionario_no_rompen_la_etiqueta():
    assert pdf.attribute_pairs(None) == [] and pdf.attribute_pairs(["Talle", "M"]) == []
    assert pdf.attribute_line("M") == ""
    v = make_variant(attrs={"Talle": "M"})
    Variant.objects.filter(pk=v.pk).update(attributes=["Talle", "M"])
    v.refresh_from_db()
    content = pdf.build_labels_pdf([v.label_code], LabelSize.objects.get(is_default=True))
    assert v.label_code.code in " ".join(pdf_text(content))


def test_dos_procesos_asignando_la_misma_variante_no_duplican(monkeypatch):
    v = make_variant()
    code = v.label_code.code
    real_filter = VariantCode.objects.filter
    calls = {"n": 0}

    class _Vacio:
        def first(self):
            return None

    def filtro(*args, **kwargs):
        calls["n"] += 1
        return _Vacio() if calls["n"] == 1 else real_filter(*args, **kwargs)

    monkeypatch.setattr(VariantCode.objects, "filter", filtro)
    row, created = codes.assign_code(v)
    assert created is False and row.code == code
    assert VariantCode.objects.count() == 1


def test_resolver_avisa_si_la_variante_esta_desactivada(admin_client):
    v = make_variant()
    Variant.objects.filter(pk=v.pk).update(is_active=False)
    data = admin_client.get(reverse("labeling:resolve"), {"code": v.label_code.code}).json()
    assert data["found"] and data["active"] is False
    assert data["state"] == "pending"


def test_reimprimir_acota_el_motivo(admin_client):
    v = make_variant()
    admin_client.post(reverse("labeling:reprint", args=[v.label_code.pk]), {"reason": "r" * 500})
    assert len(VariantCode.objects.get(pk=v.label_code.pk).prints.get().reason) == 120


def test_jsqr_viene_en_el_proyecto_sin_cambios():
    import hashlib
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent / "static" / "panel"
    lib = (root / "vendor" / "jsQR.js").read_bytes()
    assert (
        hashlib.sha256(lib).hexdigest() == "bc40c8a15196236b2314db0856f72ca0b49980cd5413b8c852a7349f5fee0859"
    )
    script = (root / "scan.js").read_text(encoding="utf-8")
    assert "data.active === false" in script and "AbortController" in script
