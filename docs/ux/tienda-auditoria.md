# Tienda mayorista: auditoría y sistema común (DDEV-93)

**Qué se hizo**
- Un solo origen de tokens: `static/brand/tokens.css` lo leen el panel (`ui-*`) y la tienda (`st-*`). Un cambio de color, borde o foco se hace una vez.
- `/mayorista/estilo/` ahora tiene la sección «Sistema común con el panel»: qué clase de la tienda equivale a cuál del panel, y los tokens compartidos.
- URLs y flujos de la tienda: sin cambios.

**Auditoría (AA)**
| Punto | Resultado |
|---|---|
| Contraste de texto, botones y alertas | Cumple 4,5:1 (par por par en `tests/test_sistema_diseno.py`) |
| Borde de campos | **Corregido**: usaba gris 400 (≈2,6:1, no llegaba a 3:1); ahora `--ui-border-strong` (3,7:1) |
| Saltar al contenido | **Agregado** (`#contenido`) |
| Idioma, h1, imágenes con alt | Cumple |
| Errores de formulario | `aria-invalid` + mensaje con texto, no solo color |
| Rendimiento | Imágenes con `loading="lazy"` y tamaño fijo; presupuestos de consultas en `tests/test_rendimiento.py` |

**Pendiente (lado Deutsch):** probar la tienda con 2–3 clientes mayoristas reales.
