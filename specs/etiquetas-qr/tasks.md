# Tasks: Códigos QR y etiquetas de variantes

**Status:** In progress (implementado el 2026-12-14; falta la prueba con la impresora y el teléfono reales)
**Last updated:** 2026-12-14
**Design:** [design.md](./design.md)

Ordenadas por dependencia. Cada tarea incluye sus tests. `§` = sección de design.md. Verificación de cada tarea: `uv run pytest -q -p no:cacheprovider -o addopts=""` mirando la línea final "N passed", y `uv run ruff check .`.

## Bloque A: Base

- [x] **T1: App `labeling`, modelos y migración**
  Satisfies: US-1, US-2, US-3
  Notas:
  - App `apps/labeling` con `VariantCode`, `LabelPrintLog`, `LabelSize` y `PlacementRule` (§Data model); agregarla a `INSTALLED_APPS`.
  - Setting `LABEL_CODE_PREFIX = "DEU-"` con su entrada en `.env.example`.
  - La migración siembra el tamaño 60 × 40 mm (por defecto) y la lista inicial de lugares por categoría.
  - Tests: restricciones de unicidad, una sola medida por defecto, no se puede borrar un código (PROTECT).

- [x] **T2: Asignación de códigos, señal y comando**
  Satisfies: US-1
  Depends on: T1
  Notas:
  - `codes.assign_code(variant)`: crea el `VariantCode` en dos pasos dentro de una transacción; si ya tiene, lo devuelve sin cambios.
  - Señal `post_save` de `Variant`: asigna código a variantes nuevas activas y a las reactivadas sin código.
  - `manage.py generar_codigos`: asigna a todas las variantes activas sin código, informa "N generados, M ya existían" y es idempotente.
  - Tests: idempotencia, dos corridas seguidas no cambian nada, el número nunca se reutiliza al desactivar, una variante nueva recibe código, formato `DEU-` + 6 dígitos, cambiar el SKU no cambia el código.

- [x] **T3: Permisos, menú y auditoría**
  Satisfies: US-7
  Depends on: T1
  Notas:
  - Permisos `labeling.manage_codes` (Administrador) y `labeling.operate_labels` (Administrador y Depósito) en `accounts/roles.py`, con sus etiquetas en castellano.
  - Entrada "Etiquetas QR" en `core/navigation.py`, dentro de "Catálogo y stock".
  - Acciones de auditoría: `labeling.codes_generated`, `labeling.labels_printed`, `labeling.variant_verified`.
  - Tests: cada rol ve u oculta la entrada y recibe 403 donde corresponde.

## Bloque B: Etiqueta en PDF

- [x] **T4: Dibujo de la etiqueta y PDF por lotes**
  Satisfies: US-2, US-3
  Depends on: T1
  Notas:
  - `apps/labeling/pdf.py` con `draw_label`, `fit_name` y `build_labels_pdf` (§Interfaces), usando ReportLab, que ya está en el proyecto.
  - QR de 20 mm más 3 mm de margen blanco, corrección de errores nivel M, contenido igual al código.
  - Franja inferior con producto, variante y lugar del envase; si la categoría no tiene lugar, solo producto y variante.
  - Orden por categoría, producto y variante; una etiqueta por página del tamaño elegido.
  - Tests con `pypdf`: texto presente (nombre, talle o color, SKU, código), cantidad de páginas, orden, la franja sin lugar, nombre largo recortado a dos líneas sin perder el talle, el contenido del QR es el código.

- [~] **T5: Hoja de prueba de impresión**
  Satisfies: US-2
  Depends on: T4
  Notas:
  - `manage.py etiquetas_prueba` genera un PDF con las tres etiquetas de ejemplo (con y sin variante, y con nombre largo) para probar la impresora y el tamaño antes del lote completo.
  - Verificación manual: se la mando al usuario para imprimirla y leerla con el teléfono.

## Bloque C: Pantalla de etiquetado

- [x] **T6: Lista de etiquetado con filtros y avance**
  Satisfies: US-4
  Depends on: T2, T3
  Notas:
  - `GET /etiquetas/` con filtros `q`, `categoria`, `producto` y `estado`, paginado, con foto, nombre, atributos, SKU, código y estado.
  - Avance "X de Y verificadas" calculado con una sola consulta agregada.
  - Con los componentes de `templates/ui/` y el registro de navegación del panel; respeta la preferencia de contraste y tamaño de letra del usuario.
  - Tests: filtros, avance, variante sin foto sin error, sin consultas repetidas por fila.

- [x] **T7: Impresión y reimpresión**
  Satisfies: US-3, US-4, US-6
  Depends on: T4, T6
  Notas:
  - `POST /etiquetas/pdf/` por selección, categoría, producto o solo pendientes; marca `printed_at`, suma `print_count` y registra `LabelPrintLog`.
  - `POST /etiquetas/variante/<pk>/reimprimir/` con motivo opcional; mismo código.
  - Selección vacía no genera PDF; variantes sin código o inactivas se omiten con aviso.
  - Tests: marcas y registro, reimpresión conserva el código y la verificación, selección vacía, omisiones.

- [x] **T8: Generar códigos y ajustes desde la pantalla**
  Satisfies: US-1, US-2, US-7
  Depends on: T2, T3, T6
  Notas:
  - `POST /etiquetas/generar/` (solo `manage_codes`), con el mismo resultado que el comando.
  - Pantalla de ajustes para tamaños de etiqueta y lugares del envase por categoría (solo `manage_codes`).
  - Tests: permisos, el tamaño por defecto es único, un lugar nuevo aparece en la etiqueta.

## Bloque D: Escaneo

- [x] **T9: API de escaneo (resolver y verificar)**
  Satisfies: US-4, US-5
  Depends on: T2, T3
  Notas:
  - `GET /etiquetas/api/resolver/` y `POST /etiquetas/api/verificar/` con las respuestas de §Interfaces.
  - Verificar es idempotente y solo marca variantes activas; el 404 y el 409 no marcan nada.
  - Tests: código válido, inexistente, de variante inactiva, doble verificación, permisos.

- [~] **T10: Pantalla de escaneo con cámara, lector USB e ingreso manual**
  Satisfies: US-5
  Depends on: T9
  Notas:
  - Plantilla `scan.html` y `static/panel/scan.js`: `BarcodeDetector` si existe; si no, jsQR en `static/panel/vendor/`.
  - jsQR 1.4.0 (licencia Apache-2.0, 257 KB) descargado el 2026-12-14 con permiso de Maximo en `static/panel/vendor/jsQR.js` (sha256 bc40c8a1…0859).
  - Interruptor "Verificar al escanear", lectura de varias etiquetas seguidas sin recargar, campo de texto que actúa como lector USB y como ingreso manual.
  - Sin permiso de cámara o sin soporte: queda el campo de texto y un aviso claro.
  - Pruebas: del servidor con tests; de la cámara a mano en el navegador local y, cuando haya HTTPS, en un teléfono.

## Bloque E: Integración y cierre

- [x] **T11: Búsqueda, calidad de datos y no mezcla con los canales**
  Satisfies: US-8, US-1
  Depends on: T2
  Notas:
  - La búsqueda del catálogo y de pedidos acepta también el código de etiqueta.
  - El panel de calidad de datos usa el código de etiqueta en lugar de `barcode` para "Sin código".
  - Tests: las importaciones de Tiendanube y de Contabilium no tocan el código de etiqueta; ningún adaptador de canal lee ni envía el código de etiqueta.

- [x] **T12: Generación inicial y guía de uso**
  Satisfies: US-1, US-4
  Depends on: T5, T7, T10, T11
  Notas:
  - Correr `generar_codigos` en la base local (749 variantes activas al 2026-12-14) con respaldo previo.
  - `docs/runbooks/etiquetado.md`: cómo imprimir, pegar y verificar, para la persona de depósito.
  - Actualizar `docs/auditoria-plan-vs-hecho.md` y la memoria del proyecto.

- [x] **T13: Auditoría del módulo**
  Satisfies: todos
  Depends on: T12
  Notas:
  - Revisión de bugs, mensajes de error al usuario, rendimiento y lógica, como en cada módulo anterior.
  - Suite completa de tests y `ruff` en verde antes de pedirte el visto bueno.
  - Qué no cubre: el escaneo con cámara en un teléfono real depende del HTTPS del servidor.

## Notas de implementación (2026-12-14)

- `[~]` = hecho, con una parte que depende de algo externo: T5 espera la prueba con la impresora real; T10 espera HTTPS y una prueba en un teléfono real.
- T10: la lectura con cámara no se probó en un navegador real (el navegador de desarrollo no tiene `BarcodeDetector` y el servidor local no levantó en el panel lateral). El servidor se verificó con tests; el JavaScript, no.
- QR: los 749 códigos decodifican bien con el detector robusto de OpenCV; con el estándar fallan 3 (DEU-000030, DEU-000573, DEU-000642). Están en la hoja de prueba para confirmarlo con un teléfono.
- Nombres largos: se agregó un tercer nivel (tres líneas a 6 pt) antes de cortar con «...», porque en varios productos el color va al final del nombre.
- T12: los códigos se generaron en la base local (respaldo previo en `local/backup_antes_etiquetas_2026-12-14.dump`). En producción se generan una vez con `generar_codigos`: si la base de producción no parte de una copia de esta, los números pueden no coincidir con los del documento de presentación.
- T13 (auditoría, 2026-12-15): se corrigieron 9 hallazgos y se agregaron 12 tests (50 en total en `tests/test_etiquetas_qr.py`). Detalle en `docs/auditoria-etiquetas-qr.md`.
- jsQR decodifica los 749 códigos (incluidos DEU-000030, DEU-000573 y DEU-000642) probado con node sobre las matrices del sistema. Falta probar la cámara en un teléfono real.
