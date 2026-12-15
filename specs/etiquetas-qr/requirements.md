# Requirements: Códigos QR y etiquetas de variantes

**Status:** Approved (2026-12-14)
**Last updated:** 2026-12-14

## Summary

Cada variante activa del catálogo recibe un código propio e inmutable, se imprime en una etiqueta con QR que dice de qué producto es, y la persona de depósito la pega y la verifica escaneándola con la cámara del teléfono. Sirve a quien etiqueta y a quien después prepara, despacha o cuenta stock con ese código.

## Goals

- Que cada variante activa (749 al 2026-12-14) tenga un código único que nunca cambia, aunque cambie su SKU.
- Que quien etiqueta sepa, sin buscar nada, qué producto y qué variante es cada etiqueta y a qué producto va.
- Que se pueda llevar el avance del etiquetado (cuántas variantes tienen la etiqueta pegada y verificada) y retomar donde se dejó.
- Que escanear una etiqueta con el teléfono muestre al instante qué es, para detectar una etiqueta pegada en el producto equivocado.
- Que los códigos sirvan después como base de la preparación, el despacho y el conteo de stock, sin rehacer las etiquetas.

## Non-goals

- Conteo de stock, ingreso de mercadería, y verificación en preparación y despacho con el código. Son módulos posteriores que usan este código.
- Publicar stock o precios en Tiendanube o Mercado Libre (módulo M12 y siguientes).
- Enviar estos códigos a Mercado Libre o Tiendanube como GTIN o código de barras oficial.
- Códigos EAN-13 de GS1 con validez comercial.
- Impresión directa a una impresora específica: esta iteración entrega un PDF a medida de la etiqueta. La impresora todavía no está definida.
- Etiquetas para los personalizados `PERS-*`, los productos de demo y las variantes inactivas.
- Nuevo diseño visual de la aplicación para teléfono: solo la pantalla de escaneo.

## User stories

### US-1: Código único e inmutable por variante

Como administrador, quiero que cada variante activa tenga un código propio, para poder etiquetar sin depender del SKU.

**Acceptance criteria** (EARS format):

- THE SYSTEM SHALL asignar a cada variante un código con el formato `DEU-` seguido de seis dígitos, único en todo el catálogo.
- WHEN un administrador ejecuta la generación de códigos THE SYSTEM SHALL asignar código a todas las variantes activas que no lo tengan, sin modificar las que ya lo tienen.
- IF se ejecuta la generación más de una vez THEN THE SYSTEM SHALL dar el mismo resultado: ninguna variante cambia de código y ningún código se repite.
- WHEN cambia el SKU, el nombre o los atributos de una variante THE SYSTEM SHALL conservar su código.
- THE SYSTEM SHALL NOT reutilizar el código de una variante desactivada ni asignarlo a otra.
- WHEN se crea una variante nueva THE SYSTEM SHALL asignarle un código automáticamente.

### US-2: Etiqueta que dice qué es y dónde va

Como persona de depósito, quiero que la etiqueta diga qué producto es y a qué producto va, para pegarla sin buscar ni memorizar códigos.

**Acceptance criteria:**

- THE SYSTEM SHALL generar para cada variante una etiqueta con: el QR, el nombre del producto, los atributos de la variante (Talle, Color, Modelo), el SKU, el código en texto y una franja "Pegar en" con el producto, la variante y el lugar del envase donde va la etiqueta.
- THE SYSTEM SHALL tomar el lugar del envase de una regla configurable por categoría (por ejemplo "cara lateral de la bolsa").
- IF la categoría no tiene lugar definido THEN THE SYSTEM SHALL mostrar la franja "Pegar en" solo con el producto y la variante.
- THE QR SHALL contener únicamente el código de la variante, sin dirección web.
- WHEN la variante tiene Talle o Color THE SYSTEM SHALL mostrarlos como "Talle: XL" y "Color: Azul", con el valor tal cual está cargado.
- IF el nombre del producto no entra en dos líneas THEN THE SYSTEM SHALL achicar la letra y, como último recurso, usar tres líneas (para no perder el color o el modelo que suele ir al final del nombre); si aun así no entra, SHALL cortarlo con «...» sin perder la línea de talle y color.
- THE SYSTEM SHALL poder leer el QR impreso con la cámara de un teléfono a 20 mm de lado.
- THE SYSTEM SHALL mostrar la etiqueta con el tamaño configurado, sin que cambie el contenido al cambiar el tamaño.

### US-3: Impresión por lotes ordenada por producto

Como persona de depósito, quiero imprimir las etiquetas agrupadas por producto, para pegarlas producto por producto sin mezclar.

**Acceptance criteria:**

- WHEN el usuario elige variantes, un producto, una categoría o todas las pendientes THE SYSTEM SHALL generar un PDF con las etiquetas de esa selección.
- THE SYSTEM SHALL ordenar el PDF por categoría, producto y variante, con todas las variantes de un producto juntas.
- WHEN el usuario elige "solo pendientes" THE SYSTEM SHALL incluir solo las variantes sin etiqueta verificada.
- IF la selección está vacía THEN THE SYSTEM SHALL decirlo y SHALL NOT generar un PDF vacío.
- THE SYSTEM SHALL permitir elegir el tamaño de etiqueta de una lista configurable.

### US-4: Pantalla de etiquetado con avance

Como responsable de depósito, quiero ver cuántas variantes ya tienen la etiqueta pegada, para saber qué falta y retomar sin repetir.

**Acceptance criteria:**

- THE SYSTEM SHALL mostrar una lista de variantes activas con foto, nombre, atributos, SKU, código y estado (sin imprimir, impresa, verificada).
- THE SYSTEM SHALL mostrar el avance como "X de Y verificadas" y poder filtrar por categoría, producto y estado.
- WHEN se genera un PDF con una variante THE SYSTEM SHALL marcarla como impresa, con fecha y usuario.
- WHEN se escanea correctamente la etiqueta de una variante en modo etiquetado THE SYSTEM SHALL marcarla como verificada, con fecha y usuario.
- WHEN el usuario cierra y vuelve a abrir la pantalla THE SYSTEM SHALL mostrar el mismo avance.
- IF una variante no tiene foto THEN THE SYSTEM SHALL mostrar el nombre y los atributos sin foto, sin error.

### US-5: Escanear con el teléfono para identificar y verificar

Como persona de depósito, quiero escanear una etiqueta con la cámara del teléfono, para ver al instante qué producto es.

**Acceptance criteria:**

- WHEN el usuario abre la pantalla de escaneo y da permiso de cámara THE SYSTEM SHALL leer el QR y mostrar el nombre del producto, los atributos, la foto, el SKU y el estado de etiquetado.
- WHILE la pantalla de escaneo está abierta THE SYSTEM SHALL poder leer etiquetas una tras otra sin recargar la página.
- IF el código no corresponde a ninguna variante THEN THE SYSTEM SHALL decir "Código no encontrado" y SHALL NOT marcar nada.
- IF el código es de una variante desactivada THEN THE SYSTEM SHALL decirlo claramente y SHALL NOT marcarla como verificada.
- IF el usuario no da permiso de cámara o su navegador no la soporta THEN THE SYSTEM SHALL ofrecer ingresar el código a mano.
- WHEN un lector USB envía un código como si fuera teclado THE SYSTEM SHALL tratarlo igual que un escaneo con cámara.

### US-6: Reimpresión sin cambiar el código

Como persona de depósito, quiero reimprimir la etiqueta de una variante cuando se dañó o se perdió, para no tener que recodificar nada.

**Acceptance criteria:**

- WHEN el usuario pide reimprimir una variante THE SYSTEM SHALL generar una etiqueta con el mismo código y SHALL NOT crear un código nuevo.
- THE SYSTEM SHALL registrar cada impresión con fecha, usuario y motivo opcional.

### US-7: Permisos y registro

Como administrador, quiero que solo ciertos roles generen códigos y vean el avance, para evitar errores y tener rastro de lo que se hizo.

**Acceptance criteria:**

- THE SYSTEM SHALL permitir generar códigos solo a quien tenga el permiso de administrar el catálogo.
- THE SYSTEM SHALL permitir imprimir, escanear y verificar a quien tenga el permiso de operar el depósito.
- WHEN se generan códigos, se imprimen etiquetas o se verifica una variante THE SYSTEM SHALL dejar registro en la auditoría con usuario, fecha y variante.
- IF un usuario sin permiso intenta una de estas acciones THEN THE SYSTEM SHALL rechazarla con un mensaje claro.

### US-8: Los códigos internos no salen a los canales

Como administrador, quiero que estos códigos no se mezclen con los códigos de barras oficiales de los canales, para no romper publicaciones.

**Acceptance criteria:**

- THE SYSTEM SHALL NOT enviar el código interno a Tiendanube ni a Mercado Libre como código de barras o GTIN.
- IF una importación trae un código de barras externo para una variante que ya tiene código interno THEN THE SYSTEM SHALL conservar el interno y guardar el externo aparte, sin pisar el interno.

## Constraints

- El código se guarda en una tabla propia (no en `Variant.barcode`, que sigue siendo el código externo de los importadores). No cambia la unidad de venta: un QR por pack, tal como se vende hoy.
- La lectura con la cámara del teléfono requiere HTTPS. En el servidor definitivo eso depende de tener el dominio y el certificado; hasta entonces funciona en el entorno local, y están siempre disponibles el ingreso manual y el lector USB.
- El sistema ya usa ReportLab para PDF y para códigos de barras en los rótulos de despacho. Se reutiliza esa librería.
- No cambia los SKU ni los precios existentes.
- El etiquetado se hace sobre las variantes activas al momento de generar (749 el 2026-12-14). Lo que se agregue después recibe código al crearse.

## Open questions

- ¿Qué impresora van a usar? Hasta saberlo, el PDF se genera a 60×40 mm por defecto y el tamaño es configurable.
- ¿Cuándo hay servidor con HTTPS? Define desde cuándo se puede escanear con la cámara fuera de la computadora local.
- ¿Qué rol del sistema es el de depósito, y quién más puede generar códigos?
- ¿Qué lugar del envase corresponde a cada categoría? Se propone una lista inicial en el diseño para que la corrijas al ver la etiqueta.
