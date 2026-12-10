# Guía de microcopy: cómo escribe el panel

Fecha: 2026-12-09 (M10-06, DDEV-76). Base: `propuesta-front.md` §2 (tono) y §6.5 (errores). Se aplica a botones, mensajes, errores, estados vacíos y ayudas.

## Tono

Voseo rioplatense (vos, probá, revisá), directo, cálido, sin dramatizar ni echar culpas. «Deutsch» siempre así. Nada de «Ha ocurrido un error», códigos sueltos ni mayúsculas sostenidas.

## Plantillas

| Tipo | Plantilla | Ejemplo |
|---|---|---|
| **Éxito** | Qué quedó hecho + (si hay) qué sigue. | «Pedido PM-1042 guardado. Ver pedido o cargar otro.» |
| **Error** | Qué pasó + qué hacer + (si corresponde) qué se conserva. | «No pudimos guardar el pedido. No se perdió nada: probá de nuevo en un momento.» |
| **Permiso** | Qué no puede el usuario + a quién pedírselo. | «Tu usuario no puede aprobar clientes. Pedíselo a un administrador.» |
| **Estado vacío** | Qué pasa + qué se puede hacer. | «No hay pedidos para preparar. Último despacho a las 14:20.» |
| **Confirmación** | La consecuencia, antes de confirmar. | «Se avisa a Tiendanube y el cliente recibe el aviso. ¿Seguimos?» |
| **Error de la página** | Qué pasó + qué hacer + código de referencia. | «Algo salió mal de nuestro lado. Probá de nuevo. Si sigue, avisale a Maico con este código: 8F2A9K.» |

## En vez de / decir (30 ejemplos)

| # | En vez de | Decir |
|---|---|---|
| 1 | Error 500 | No pudimos guardar. No se perdió nada: probá de nuevo en un momento. Si sigue, avisale a Maico con este código. |
| 2 | Campo obligatorio | Falta el CUIT. Sin él no podemos facturar. |
| 3 | Valor inválido | El mínimo de compra es $120.000. Este pedido llega a $98.500. |
| 4 | Permiso denegado | Tu usuario no puede aprobar clientes. Pedíselo a un administrador. |
| 5 | Error de conexión con Mercado Libre | Mercado Libre no respondió. Probá de nuevo en un minuto; la pregunta sigue sin responder. |
| 6 | Acción desconocida | No entendimos qué querías hacer. Recargá la página (F5) y probá de nuevo. |
| 7 | Estado desconocido: x | No reconocemos ese estado. Recargá la página y probá de nuevo. |
| 8 | Transición no permitida | No se puede pasar de «Nuevo» a «Listo». Mirá las opciones disponibles en la ficha del pedido. |
| 9 | Cantidad inválida | La cantidad de ZAP-9 tiene que ser mayor a 0. Poné 1 o más. |
| 10 | Email inválido | Escribí un email válido: falta la @ o el dominio. Ejemplo: nombre@empresa.com. |
| 11 | Pedido no editable | En los pedidos de Tiendanube y Mercado Libre el cobro y la factura los informa el canal: no se editan acá. |
| 12 | Falta el comprobante | Falta el número de comprobante de Contabilium. Sin él no sabemos qué factura es. |
| 13 | Línea inválida | Esa línea no es de esta devolución. Recargá la página y probá de nuevo. |
| 14 | No tiene permiso | Tu rol no incluye esta sección. Pedile a un administrador que te dé el permiso. |
| 15 | 404 | No encontramos esa página. Puede que el enlace esté mal escrito o que ya no exista. |
| 16 | Sesión expirada | La página estuvo abierta mucho tiempo. Volvé atrás, recargá (F5) y probá de nuevo. |
| 17 | Guardado | Listo, guardamos los datos. |
| 18 | No hay resultados | No hay pedidos con esos filtros. Probá sacando alguno. |
| 19 | Eliminar | Cancelar pedido (con: «Se cancela el pedido y no se puede deshacer.») |
| 20 | Enviar | Enviar respuesta |
| 21 | Cargando | Preparando etiquetas… |
| 22 | OK | Entendido |
| 23 | Alerta crítica | Reclamo nuevo que requiere respuesta: respondelo hoy. |
| 24 | Pendiente | Pendiente de cobro (con ícono, no solo color) |
| 25 | Vencido | Venció hace 40 min (rojo, con ícono) |
| 26 | N/A | — (raya, no «N/A») |
| 27 | Seleccione una opción | Elegí la forma de entrega. |
| 28 | Operación exitosa | Pedido en «En preparación». |
| 29 | Contacte al administrador | Pedíselo a un administrador. |
| 30 | Falló la integración | Mercado Libre se desconectó. Reconectalo desde Sistema › Integraciones. |

## Formularios

Una columna, etiqueta arriba, ayuda breve debajo del campo. El error se muestra **al salir del campo** (no antes) y, al enviar, en un resumen arriba con enlace a cada campo; el foco va al resumen y se conserva lo ingresado. Todos los formularios se envían una sola vez: el botón se deshabilita y dice «Enviando…» (`static/panel/ui.js`).

## Revisión de mensajes de error (≥ 30)

Los mensajes de pedido manual, estados, cobro, devoluciones, mayoristas y despacho se revisaron contra la plantilla (qué pasó + qué hacer). Se reescribieron los que no decían qué hacer (ver ejemplos 6 a 13). Los que ya cumplían se dejaron: «Agregá al menos un producto.», «Elegí la forma de entrega.», «No encontramos ese cliente. Buscalo de nuevo.», «Elegí un cliente o cargá el nombre del cliente nuevo.», «Uno de los productos ya no está en el catálogo. Sacalo y buscalo de nuevo.», «Revisá el precio de X: tiene que ser un número.», «Revisá la cantidad de X: tiene que ser un número entero.», «Marcá al menos un cliente de la tabla.», «Primero hay que registrar la recepción.», «Indicá la cantidad recibida de al menos un producto.», «Indicá si cada producto es apto para reventa o está dañado.» y los de permisos («No tenés permiso para…» + a quién pedirlo).

## Pendiente de Deutsch

Revisar y aprobar esta guía y el glosario (`glosario.md`); definir quién da la capacitación corta por rol (≤ 30 min).
