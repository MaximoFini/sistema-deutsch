# Etiquetado con QR: guía para el depósito

Cada variante activa del catálogo tiene un código propio (`DEU-000123`) que va en el QR de su etiqueta.
El código no cambia nunca, aunque cambie el SKU o el nombre del producto. Se pega **una etiqueta por
unidad**: si de una variante hay 7 unidades, las 7 llevan la misma etiqueta.

## Antes de empezar (administración)

1. En el menú, **Catálogo y stock › Etiquetas QR**.
2. Si arriba dice «Hay N variantes activas sin código», tocar **Generar códigos**. Solo lo hace quien
   tiene el permiso de administrar etiquetas. Repetirlo no cambia los códigos ya asignados.
3. En **Ajustes** se elige el tamaño de etiqueta (60 × 40 mm por defecto) y el lugar del envase donde
   va cada categoría («Pegar en»).
4. Antes del lote completo, imprimir la hoja de prueba (`manage.py etiquetas_prueba`) y leerla con el
   teléfono para confirmar que el tamaño y la nitidez andan bien.

## Imprimir y pegar

1. En **Etiquetas QR**, filtrar por categoría y tocar **Imprimir todo lo filtrado sin verificar**, o
   marcar variantes sueltas y tocar **Imprimir las marcadas**.
2. El archivo sale ordenado por categoría, producto y variante: todas las variantes de un producto
   juntas. Se pega producto por producto.
3. Cada etiqueta dice el producto, la variante (talle y color), el SKU y, en la franja de abajo, **dónde
   va** («Pegar en»).
4. Si una etiqueta se daña o se pierde, **Reimprimir** en esa fila: sale con el mismo código.

## Verificar con el teléfono

1. Abrir **Etiquetas QR › Escanear** y tocar **Abrir la cámara** (la primera vez el navegador pide
   permiso).
2. Apuntar al QR. El sistema muestra el producto, la variante, el SKU y la foto. Con «Verificar al
   escanear» encendido, la etiqueta queda marcada como verificada.
3. Si lo que se ve no es el producto que tenés en la mano, la etiqueta está pegada donde no va.
4. Sin cámara: escribir el código a mano o usar un lector USB (escribe el código y manda Enter).

La cámara solo funciona si el sistema se abre con una dirección segura (HTTPS). Hasta que el servidor
esté publicado, usar el campo de texto o el lector USB.

## Cosas que conviene saber

- Las variantes inactivas no se etiquetan ni se pueden verificar (el sistema avisa).
- Una variante nueva recibe su código sola al crearse.
- Los códigos de etiqueta son internos: no se envían a Tiendanube ni a Mercado Libre.
- Un nombre muy largo se achica a tres líneas; si aun así no entra, termina en «...». El color o el talle
  siempre se ven en su propia línea.
