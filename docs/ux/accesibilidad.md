# Accesibilidad WCAG 2.2 AA y rendimiento percibido (DDEV-84)

**Automático** (`tests/test_accesibilidad_m10.py` + `tests/test_sistema_diseno.py`), sobre 12 pantallas principales:
idioma, enlace «Saltar al contenido», una h1, imágenes con alt, todo campo con etiqueta, tablas con título y `scope`, estados con texto (no solo color), contraste de pares de tokens (4,5:1; 7:1 en alto contraste), alto contraste y tamaño de texto por usuario.

**Agregado en esta etapa**
- 2.4.11 foco no oculto: `scroll-padding-top` por la barra fija.
- 2.5.8 objetivo mínimo 24 px en botones chicos, enlaces de tabla y menú.
- Colores forzados de Windows (`forced-colors`): bordes que no dependen del fondo.
- Atajos de teclado (`?`, `g`+letra, `j/k`): se apagan al escribir y se pueden desactivar en Preferencias.

**Rendimiento percibido:** espacio reservado para contadores, esqueletos de carga, un solo envío por formulario («Enviando…»), presupuestos de consultas por pantalla.

**Manual, pendiente del lado Deutsch** (no se puede automatizar): recorrido con lector de pantalla (NVDA), navegación solo con teclado en Preparar/Despacho, prueba a 200 % de zoom.
