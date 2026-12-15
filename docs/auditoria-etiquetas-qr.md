# Auditoría del módulo Etiquetas QR (2026-12-15)

Alcance: `apps/labeling`, `static/panel/scan.js`, plantillas `templates/labeling/`, integración con catálogo, búsqueda y calidad de datos. Revisión de bugs, mensajes al usuario, rendimiento y lógica.

## Hallazgos corregidos

| # | Gravedad | Hallazgo | Corrección | Test |
|---|---|---|---|---|
| 1 | Alta | «Imprimir las marcadas» sin marcar nada imprimía **todo** lo filtrado y lo daba por impreso. | Sin marcas y sin «solo sin verificar» avisa «Marcá al menos una etiqueta». | `test_imprimir_las_marcadas_sin_marcar_nada_no_imprime_todo` |
| 2 | Media | `ids` o `size` con dígitos no ASCII (por ejemplo «²») daban error 500. | `_is_id` acepta solo dígitos ASCII. | `test_ids_y_tamano_con_digitos_raros_no_rompen` |
| 3 | Media | Verificar con un código JSON que no es texto (`123`, `null`, lista) daba error 500. | `normalize` devuelve vacío si no es texto; la vista lo descarta. | `test_verificar_con_un_codigo_que_no_es_texto_no_falla`, `test_normalizar_acepta_cualquier_cosa` |
| 4 | Media | Ajustes: `id` de tamaño no numérico y categoría de más de 150 caracteres daban error 500. | Se valida el id y se recorta la categoría. | `test_ajustes_con_datos_invalidos_no_rompen` |
| 5 | Media | Sin ningún tamaño de etiqueta cargado, imprimir fallaba. | Mensaje «No hay ningún tamaño de etiqueta cargado». | `test_sin_ningun_tamano_cargado_avisa_en_vez_de_fallar` |
| 6 | Baja | El tope de 2000 etiquetas no valía para las marcadas a mano. | El tope se aplica también a `ids`. | `test_el_limite_de_etiquetas_tambien_vale_para_las_marcadas` |
| 7 | Baja | Atributos que no son un diccionario rompían la etiqueta. | `attribute_pairs` los ignora. | `test_atributos_que_no_son_un_diccionario_no_rompen_la_etiqueta` |
| 8 | Baja | Dos procesos asignando código a la misma variante a la vez: el segundo fallaba. | `assign_code` atrapa el `IntegrityError` y devuelve el código existente. | `test_dos_procesos_asignando_la_misma_variante_no_duplican` |
| 9 | Baja | Escaneo: sin verificar, una etiqueta de variante desactivada no avisaba; una consulta colgada dejaba de escanear para siempre; el mensaje de error no hablaba de sesión vencida. | Aviso de variante desactivada, tiempo máximo de 10 s por consulta y mensaje con «volvé a iniciar sesión». | `test_resolver_avisa_si_la_variante_esta_desactivada`, `test_jsqr_viene_en_el_proyecto_sin_cambios` (verifica que `scan.js` tiene los cambios) |

También se acotó el motivo de reimpresión a 120 caracteres (`test_reimprimir_acota_el_motivo`).

## Revisado sin hallazgos
- Permisos: cada pantalla y cada API exigen `operate_labels` o `manage_codes`; Ventas no entra.
- Rendimiento: la lista hace un número fijo de consultas (test existente con tope de 20); el PDF de 749 etiquetas se genera sin problemas.
- Concurrencia: la verificación usa `select_for_update` y audita una sola vez.
- Los importadores no crean variantes con `bulk_create`, así que la señal asigna el código siempre. `generar_codigos` cubre cualquier hueco.
- El código de etiqueta no viaja a Tiendanube ni a Mercado Libre (test que escanea `apps/integrations`).
- jsQR 1.4.0 (Apache-2.0) decodifica los 749 códigos con node.

## Lo que no se pudo verificar
- Cámara en un teléfono real: necesita HTTPS en el servidor. `scan.js` pasa `node --check` pero no se ejecutó en un navegador.
- Impresión en papel: sigue sin definirse la impresora.
- Tres códigos (`DEU-000030`, `DEU-000573`, `DEU-000642`) no los lee el detector estándar de OpenCV; están en la hoja de prueba para probarlos con un teléfono.
