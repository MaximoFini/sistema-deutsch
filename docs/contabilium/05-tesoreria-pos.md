# 05. Tesorería y punto de venta

Relevado el 2026-12-09 sobre la cuenta real de Deutsch (Plan Pro), solo con GET de páginas y scripts. La cuenta tiene una sola caja ("Caja en pesos"), tres entidades (Default, MercadoPago, PagoNube), cero cheques y cero movimientos de fondos, así que los listados se vieron vacíos y casi todo sale de los formularios y los scripts. El módulo de punto de venta web **no está contratado**: Mi cuenta → Punto de venta (PDV) (`/modulos/miCuenta/pdv.aspx`) muestra la oferta del plan FULL ("Módulo de punto de venta web") [pantalla]. Por eso el POS se reconstruye con el reporte Turnos PDV, las condiciones de venta, los avisos de "caja en uso desde PDV" y la ayuda pública.

## 1. Resumen

- **Dónde está la plata**: cajas (efectivo, una por moneda o por mostrador) y entidades (cuentas bancarias, billeteras como Mercado Pago y tarjetas), cada una con moneda, saldo inicial y saldo actual.
- **Cómo se mueve**: cobranzas y pagos impactan solas en caja o banco; además hay movimientos manuales de caja, movimientos bancarios manuales o importados por CSV, y transferencias entre cuentas (movimiento de fondos).
- **Cierre**: el "arqueo" de una caja congela todo lo anterior a la fecha; se puede deshacer el último.
- **Cheques**: cartera de cheques propios y de terceros con acciones (depositar, acreditar, debitar, cobrar por ventanilla, rechazar) que mueven banco o caja.
- **Punto de venta**: turnos de caja por usuario y caja, con monto de apertura, efectivo contado al cierre y diferencia. Para Deutsch (un local físico) es lo más valioso del módulo.

## 2. Pantallas

### 2.1 Entidades (bancos)

| | |
|---|---|
| URL | `/modulos/tesoreria/bancos.aspx` (listado), `bancose.aspx` (alta y edición) [pantalla] |
| Para qué | Alta de cuentas bancarias, billeteras y tarjetas donde entra o sale plata |
| Filtros | Un texto libre: "Entidad o Nombre de cuenta" [pantalla] |
| Columnas | Tipo, Entidad, Nombre de Cuenta, Moneda, Saldo Actual [pantalla] |
| Acciones | Nueva entidad, editar, eliminar (con confirmación), exportar [pantalla] [script] |

En Deutsch hoy hay tres entidades: "Default", "MercadoPago" y "PagoNube" (esta última con la descripción "Pago Nube - Tienda online") [pantalla]. Las crearon la integración y el alta inicial.

### 2.2 Cajas

| | |
|---|---|
| URL | `/modulos/tesoreria/caja.aspx`; el alta y edición de movimiento es `cajase.aspx?IdCaja=N` o `cajase.aspx?ID=N` (no es modal, es página) [script] |
| Para qué | Ver y cargar los movimientos de una caja, administrar cajas y conceptos, arquear |
| Filtros | Caja (obligatoria), Tipo de movimiento (Todos, Ingreso, Egreso), Periodo (últimos 60, 30, 15, 7 días, Ayer, Hoy, Otro período con Fecha desde y hasta), y un selector "Mostrar todo / Excluir asientos manuales" [pantalla] |
| Columnas | Fecha, Concepto, Medio de Pago, Estado, Observaciones, Moneda, Debe (ingreso, en verde), Haber (egreso, en rojo), Saldo (acumulado) [pantalla]. Las filas vienen agrupadas bajo un encabezado por grupo [script] |
| Totales | "Saldo sin arquear: ARS x" y "Total: ARS x" arriba de la grilla [script] |
| Acciones de cabecera | Nuevo movimiento, Arqueo, Cancelar último arqueo, Exportar, Administración de cajas (modal: Nombre, Moneda, Activo SI/NO) [pantalla] |
| Acciones por fila | Editar y Eliminar, solo si el estado es "Cargado" y el movimiento es editable; cada botón se deshabilita si falta el permiso [script] |
| Al lado del filtro | "(ÚLTIMO ARQUEO: fecha)" cuando hubo arqueo [script] |

Formulario de movimiento (`cajase.aspx`) [pantalla]: Caja*, Fecha, Tipo de movimiento* (Debe (Ingreso) o Haber (Egreso)), Moneda, Importe*, Tipo de cambio*, Cuenta contable* (solo si la cuenta usa plan de cuentas), Medio de pago (Efectivo, Cheque, Cuenta corriente, Tarjeta de debito, Tarjeta de credito, Ticket, Transferencia, Otro), Nro de ticket, Centro de costo, foto del comprobante, Observaciones, y el Concepto (categoría) con su propio modal "Administración de Conceptos" (alta, edición y baja de conceptos con un solo campo, Nombre).

### 2.3 Cheques

| | |
|---|---|
| URL | `/modulos/tesoreria/cheques.aspx`, `chequese.aspx` [pantalla] |
| Para qué | Cartera de cheques propios y de terceros y sus acciones |
| Vistas | Listado y Calendario (botón que alterna "Ver listado"; el calendario se arma con la API v2 `cheques/GetCalendar`) [script] |
| Filtros | Tipo, texto libre (condición), Factura, Estado y Fecha hasta. Estados de filtro: en cartera, a vencer, vencidos, depositados, acreditados, debitados, ventanilla, rechazados, utilizados [script]. Con "a vencer" se desactiva la fecha hasta |
| Listado | Se pide a la API v2 `cheques/GetPageWithFilters` (paginado) [script]. Con la cuenta vacía la pantalla muestra solo "Aún no has creado ningún cheque" y "Crea un cheque" [pantalla] |
| Acciones | Nuevo cheque, editar, eliminar ("¿Está seguro que desea eliminar el cheque numero: …"), exportar a Excel, **Nueva acción** (modal) y **Detalle de movimientos** de cada cheque (columnas Movimiento y Fecha, con editar fecha y eliminar acción) [pantalla] [script] |

Formulario del cheque (`chequese.aspx`) [pantalla]: ¿Es cheque propio?, Banco* (lista de bancos argentinos si es de terceros; si es propio, una de nuestras entidades y la moneda queda fija a la de esa entidad), Nro. de Cheque*, Emisor, Importe*, Moneda, Estado* (Libre, Usado, Depositado, Rechazado), Fecha emisión*, Fecha de cobro*, Fecha de vencimiento*, foto, Observaciones.

Modal de acción [pantalla] [script]: Seleccione un tipo de movimiento* (Rechazado, Debitado, Depositado, Acreditado, Ventanilla), Cheques* (selección múltiple, la lista depende de la acción), fecha de la acción (el rótulo cambia: Fecha de rechazo, de depósito, de débito, de acreditación, de cobro), Banco* (solo para Depositar y Debitar), Caja* (solo para Ventanilla), Tipo de cambio* (si el cheque está en otra moneda).

### 2.4 Movimiento de fondos

| | |
|---|---|
| URL | `/modulos/tesoreria/MovimientoDeFondos.aspx`, `MovimientoDeFondose.aspx` [pantalla] |
| Para qué | Pasar plata entre cajas y entidades (por ejemplo, depositar el efectivo del local en el banco o pasar de Mercado Pago al banco) |
| Formulario | Cuenta origen*, Cuenta destino* (las dos listas mezclan entidades y cajas, con valores `BANCO_id` y `CAJA_id`), Fecha de movimiento*, Moneda, Importe*, Tipo de cambio*, Centro de costo / División de negocio, foto, Observaciones [pantalla] |
| Listado | Con datos, paginado y exportable; vacío muestra "Crea un movimiento de fondo" [pantalla] [script] |
| Acciones | Nuevo, editar, eliminar ("¿Está seguro que desea eliminar el movimiento de fondo?") [script] |

### 2.5 Movimientos bancarios

| | |
|---|---|
| URL | `/modulos/reportes/DetalleBancario.aspx` (listado); alta y edición de movimiento manual `/modulos/tesoreria/bancosDetalle.aspx` [pantalla] [script] |
| Filtros | Entidad, Tipo Movimiento (Todos, Egreso, Ingreso), Acción (Todos, Cobranza, Debito, Mov. bancario, Mov. de fondo, Pago), Nro Ref/Comprobante, Fecha desde y hasta (valida que desde ≤ hasta) [pantalla] |
| Columnas | Fecha, Entidad, Acción, Forma de pago, Nro Ref, Comprobante, Debe, Haber [pantalla] |
| Acciones | Nuevo movimiento, exportar; editar lleva al documento de origen según el tipo (movimiento bancario, pago, cobranza, movimiento de fondo o asiento manual) [script] |
| Formulario manual | Entidad*, Tipo de movimiento* (Debe/Ingreso o Haber/Egreso), Centro de costo, Concepto* (texto), Nro de ticket, Cuenta contable*, Fecha*, Moneda*, Importe*, Tipo de cambio*, Observaciones, y una categoría con su modal "Administración de categorías" [pantalla] |

**No hay conciliación bancaria** como función: no existe pantalla, botón ni método que marque un movimiento como conciliado contra un extracto [script]. Lo más cercano es el importador.

Importador `/importar.aspx?tipo=MovimientosBancarios` [pantalla] [script]: CSV separado por punto y coma, 11 columnas fijas: Fecha, Concepto, importe, Tipo de movimiento (ingreso o egreso), Banco (se identifica por el número de cuenta de la entidad), Cuenta contable, categoria (con formato `Padre|Hijo`), ticket, observaciones, medio de pago, Tipo de cambio. Importes sin separador de miles y con coma decimal. La moneda sale de la cuenta. Dos pasos: "Continuar" lee y valida cada fila (resultado OK o ERROR, con filtro Ver todos, Ver errores, Ver OK) y "Importar" graba solo si todo da OK. El ejemplo oficial son débitos del impuesto a los débitos y créditos bancarios, o sea, la idea es pasar el extracto del banco.

### 2.6 Reportes de referencia

| Reporte | URL | Qué muestra |
|---|---|---|
| Saldos de liquidez | `/modulos/reportes/flujoIngresosEgresos.aspx` | Por entidad o caja: Ingresos, Egresos, Total, entre fechas y en una moneda [pantalla] |
| Liquidez anual | `/modulos/reportes/utilidad.aspx` | Por mes de un año: Ingresos (Ventas, Cajas/Bancos, Total), Egresos (Compras, Cajas/Bancos, Total) y Ganancia, con gráfico [pantalla] |
| Ventas por puntos de venta mensuales | `/modulos/reportes/ventas-por-pdv-mensual.aspx` | Ventas por punto de venta con período (Hoy, Mes actual, últimos 3 o 6 meses, Personalizado), moneda, tabla y gráfico de líneas por punto de venta [pantalla] [script] |
| Turnos PDV | `/modulos/reportes/turnos-pdv.aspx` | Ver 2.7 |

### 2.7 Turnos PDV (lo único que se ve del POS)

| | |
|---|---|
| URL | `/modulos/reportes/turnos-pdv.aspx`; en el menú solo aparece para Argentina [script] |
| Filtros | Fecha desde y hasta, Estado (Abierto, Cerrado), Punto de venta, Caja, Usuario (Todos o un usuario de la cuenta) [pantalla] |
| Columnas | Turno, Estado, Usuario, Apertura, Cierre, Total del turno, Efectivo en caja ingresado, Diferencia de caja (con ícono distinto si es negativa o positiva), Ver detalle [pantalla] [script] |
| Detalle del turno | Fecha (inicio y fin), Punto de venta, Vendedor, Caja, Observaciones; bloque "Detalle total": Monto de apertura, una fila por forma de pago con su importe, Total cobrado, Total pendiente de cobro (si hay), Total ingresos, Diferencia de caja (solo si el turno está cerrado y es distinta de cero); bloque "Detalle de ingresos": una fila por tipo de comprobante (por ejemplo factura B, con su id) y las notas de crédito restando, con su total; bloque "Detalle de egresos": una fila por egreso y "Total egresos en efectivo"; al pie "Total del turno" y "Efectivo en caja", con la leyenda "¿Cómo se compone? Monto de apertura (Base inicial) + Ventas en efectivo - Devoluciones - Egresos" [pantalla] [script] |

### 2.8 Configuración relacionada

- **Condiciones de venta** (`/modulos/miCuenta/condicionesVenta.aspx`): columnas Nombre, Cobranza automática, Visible POS offline, Por defecto. Formulario: Nombre, Tipo (Contado, Credito), Estado, Visible en Punto de venta Offline (SI/NO), ¿Por Defecto?, ¿Desea generar la cobranza automática?, Forma de cobro (Débito, Depósito, Efectivo, Transferencia), Banco, Caja [pantalla]. Si la cuenta usa POS offline y se cambia la cobranza automática de una condición existente, avisa "puede afectar los movimientos de caja si se está usando en el punto de venta" y sugiere crear una condición nueva [pantalla] [script].
- **Punto de venta (PDV)** en Mi cuenta: `/modulos/miCuenta/pdv.aspx`; en Plan Pro solo muestra la oferta de planes [pantalla].

### 2.9 App Punto de Venta (según la ayuda pública)

Fuentes [ayuda]: [¿Qué es Contabilium Punto de Venta?](https://ayuda.contabilium.com/hc/es/articles/360061319994), [Configuración del Punto de Venta](https://ayuda.contabilium.com/hc/es/articles/1500006349721), [Turnos en la app](https://ayuda.contabilium.com/hc/es/articles/46732217429779), [Egresos de caja](https://ayuda.contabilium.com/hc/es/articles/26646881857811), [Movimientos de caja](https://ayuda.contabilium.com/hc/es/articles/15132188641811), [Comprobantes desde el PDV](https://ayuda.contabilium.com/hc/es/articles/1500006447481), [Cambios y devoluciones](https://ayuda.contabilium.com/hc/es/articles/28488194983571), [QR de Mercado Pago](https://ayuda.contabilium.com/hc/es/articles/4406923967763), [Print Service](https://ayuda.contabilium.com/hc/es/articles/49285769945107). El artículo viejo del "POS Web" ya no existe (404).

| Tema | Qué hace |
|---|---|
| Qué es | App aparte, con costo adicional, para Windows 10+ (Android anunciado). Funciona sin internet y sincroniza los comprobantes cuando vuelve la conexión. Hasta 3 ventas simultáneas, guardado automático ante cortes |
| Acceso | Permiso de usuario "POS Offline"; extras por usuario: Modificar precios, Seleccionar vendedor y "Desc. Máx." (porcentaje máximo de descuento; si lo supera pide contraseña de administrador; 0 o vacío = sin descuentos) |
| Cliente por defecto | Un cliente Consumidor Final con código `cfdefault` |
| Medios de cobro | Son las condiciones de venta marcadas "Visible en Punto de Venta Offline"; cada una lleva su caja o banco y si genera cobranza automática |
| Venta | Búsqueda por nombre, SKU o lector de código de barras; filtros con stock, tipo y rubro; stock por depósito; edición de cantidad, % de bonificación por ítem y precio final (con permiso); descuento y recargo global en pesos o porcentaje; emite factura, orden de venta o presupuesto; envío por mail |
| Devoluciones y cambios | Ítem en negativo genera nota de crédito automática y devuelve stock; botón "Anular" justo después de la venta; cambio por igual valor usa la NC como forma de cobro; por mayor valor cobra la diferencia; ticket de cambio |
| QR Mercado Pago | Crea una orden por el total y el cliente escanea el QR de la caja; requiere que soporte vincule el QR a una caja |
| Impresión | "Print Service" aparte: impresora térmica de 58 u 80 mm, gaveta de dinero, logo, leyenda al pie, qué datos imprime. No hay controlador fiscal: imprime el comprobante electrónico con CAE |
| Turnos | Se activan en Mi cuenta → Preferencias → Punto de Venta (PDV) → Turnos, con opción "Recibir mail de cierre de turno" a una o varias casillas. Apertura: Base inicial y "Origen de la base inicial". Durante el turno: Movimientos de caja con totales por medio de pago, totales por tipo de venta, "+ Egreso" e impresión en formato ticket. Cierre: Efectivo en caja y Observaciones. Lo cierra quien lo abrió o un administrador. No se recomienda el mismo usuario en dos equipos a la vez |
| Contabilidad | Las diferencias de caja van a una cuenta contable "Diferencias de caja" (solo con plan Full) |
| Limitación | El historial de movimientos del día queda en la computadora donde se hicieron |

## 3. Entidades y campos

### Entidad (banco, billetera o tarjeta)

| Campo | Tipo | Oblig. | Valores | Regla |
|---|---|---|---|---|
| tipo | código | sí | B = Banco, T = Tarjeta [pantalla] | Mercado Pago se carga como Banco |
| banco base | FK a tabla de bancos argentinos | sí | lista fija de bancos (Nación, Provincia, Ciudad, Galicia, etc.) [pantalla] | |
| estado | bool | sí | Activa, Inactiva | |
| nombre de cuenta | texto | sí | | Se guarda en el campo "nroCuenta": es a la vez nombre y número de cuenta [script]. El importador busca la entidad por este valor |
| ejecutivo, dirección, teléfono, email, observación | texto | no | | Datos de contacto del banco |
| moneda | FK moneda | sí | | Fija la moneda de todos sus movimientos y de los cheques propios de esa cuenta |
| saldo inicial | decimal | no | | Saldo de partida; el saldo actual = saldo inicial + ingresos − egresos [inferido] |
| cuenta contable | FK plan de cuentas | sí si usa plan de cuentas | | |

### Caja

| Campo | Tipo | Oblig. | Valores | Regla |
|---|---|---|---|---|
| nombre | texto | sí | | [pantalla] |
| moneda | FK moneda | sí | por defecto la de la cuenta | No se puede cambiar una vez creada (el selector se deshabilita en edición) [script] |
| activo | bool | sí | SI, NO | No se puede desactivar si una condición de venta la usa. "Si está inactiva no se puede usar desde la fecha de inactivación en adelante": guarda fecha de baja [script] |
| fecha de último arqueo | fecha | no | | Y la del arqueo previo, para poder deshacer [script] |

### Concepto de caja

| Campo | Tipo | Oblig. | Regla |
|---|---|---|---|
| nombre | texto | sí | Catálogo libre, editable y eliminable desde el formulario del movimiento [script] |

### Movimiento de caja

| Campo | Tipo | Oblig. | Valores | Regla |
|---|---|---|---|---|
| caja | FK | sí | | La moneda se propone desde la caja [script] |
| fecha | fecha | sí | | "La fecha no puede ser posterior al año corriente." [script]. No puede ser anterior o igual al último arqueo [pantalla] |
| tipo | enum | sí | Ingreso, Egreso | |
| concepto | FK concepto | sí | | |
| importe | decimal | sí | > 0 | "El importe debe ser mayor a 0" [script] |
| moneda, tipo de cambio | FK, decimal | sí | | Tipo de cambio obligatorio si la moneda no es la base [script] |
| medio de pago | enum | no | Efectivo, Cheque, Cuenta corriente, Tarjeta de debito, Tarjeta de credito, Ticket, Transferencia, Otro | [pantalla] |
| nro de ticket | texto | no | | |
| cuenta contable | FK | si usa plan corporativo | | |
| centro de costo | FK | no | | |
| foto | archivo | no | | |
| observaciones | texto | no | | |
| estado | enum | sistema | "Cargado" y otros no visibles | Solo "Cargado" se edita o elimina [script]. Los arqueados quedan bloqueados [inferido: otro estado del tipo "Consolidado"] |
| origen | sistema | | manual, cobranza, pago, asiento manual, turno PDV, mov. de fondos | El filtro "Excluir asientos manuales" lo confirma [pantalla] |
| motivo de anulación | texto | al revertir/eliminar | | "El motivo es obligatorio" [script] |

### Cheque

| Campo | Tipo | Oblig. | Valores | Regla |
|---|---|---|---|---|
| es propio | bool | sí | | Propio: banco = una entidad nuestra y moneda fija de esa entidad. De terceros: banco = banco emisor de la lista [script] |
| banco | FK | sí | | |
| número | texto | sí | | |
| emisor | texto | no | | Librador (para terceros) |
| importe | decimal | sí | > 0 | "El importe debve ser mayor a 0" (sic) [script] |
| moneda | FK | no | | |
| estado | enum | sí | Libre, Usado, Depositado, Rechazado | [pantalla] |
| fecha emisión, fecha de cobro, fecha de vencimiento | fecha | sí | | En el alta rápida desde cobranzas, el vencimiento se propone a cobro + 30 días [script] |
| foto, observaciones | | no | | |

### Acción de cheque

| Campo | Tipo | Oblig. | Valores | Regla |
|---|---|---|---|---|
| acción | enum | sí | Depositado, Acreditado, Debitado, Ventanilla, Rechazado (y Usado cuando se entrega en un pago) [script] | |
| cheques | lista | sí | | Se aplica a varios a la vez |
| fecha | fecha | sí | | Editable después ("Editar fecha") si la acción lo permite [script] |
| banco | FK entidad | Depositado, Debitado | | |
| caja | FK | Ventanilla | | |
| tipo de cambio | decimal | si otra moneda | | |

### Movimiento de fondos

| Campo | Tipo | Oblig. | Regla |
|---|---|---|---|
| origen, destino | caja o entidad | sí | "La cuenta origen no puede ser igual a la cuenta destino"; se quitan de la lista las cajas o entidades inactivas a la fecha [script] |
| fecha | fecha | sí | |
| importe | decimal | sí | > 0 |
| moneda, tipo de cambio | | sí | La moneda de cada punta se lee de la entidad o caja; tipo de cambio obligatorio y > 0 [script] |
| centro de costo, foto, observaciones | | no | |

### Movimiento bancario manual

Como el de caja pero sobre una entidad: Entidad, Tipo (Ingreso/Egreso), Concepto (texto libre, no catálogo), Categoría (catálogo propio), Nro de ticket, Cuenta contable, Fecha, Moneda (la de la entidad), Importe, Tipo de cambio, Observaciones, Centro de costo [pantalla] [script].

### Turno PDV (reconstruido)

| Campo | Origen | Nota |
|---|---|---|
| título o número de turno | [pantalla] | "Turno" en la grilla |
| estado | [pantalla] | Abierto, Cerrado |
| punto de venta, caja, usuario (vendedor) | [pantalla] | Un turno por caja abierta a la vez [inferido del aviso "Esta caja tiene un turno abierto"] |
| fecha inicio, fecha fin | [pantalla] | |
| base inicial (monto de apertura) | [script] | |
| total teórico (total del turno) | [script] | |
| total ingresado (efectivo en caja contado) | [script] | |
| diferencia | [script] | total ingresado − efectivo esperado [inferido] |
| total pendiente, total egresos | [script] | |
| observaciones | [script] | |
| formas de pago, tipos de venta, egresos | [script] | Desgloses del detalle |

## 4. Flujos y estados

### Ciclo de vida del cheque

```mermaid
stateDiagram-v2
    [*] --> EnCartera: alta manual o cobranza con cheque de terceros
    [*] --> Emitido: pago con cheque propio
    EnCartera --> Usado: endoso, se entrega en un pago a proveedor
    EnCartera --> Depositado: acción Depositar (elige entidad)
    EnCartera --> Ventanilla: acción Cobrar por ventanilla (elige caja)
    EnCartera --> Rechazado: acción Rechazar
    Depositado --> Acreditado: acción Acreditar
    Depositado --> Rechazado: acción Rechazar
    Emitido --> Debitado: acción Debitar (elige entidad)
    Emitido --> Rechazado: acción Rechazar
    EnCartera --> Vencido: pasa la fecha de vencimiento sin acción
    Acreditado --> [*]
    Ventanilla --> [*]
    Debitado --> [*]
    Usado --> [*]
```

El estado guardado tiene cuatro valores (Libre, Usado, Depositado, Rechazado) y la última acción (vacía, Depositado, Acreditado, Debitado, Ventanilla, Rechazado, Usado) completa el cuadro. Los filtros del listado combinan ambos [script]:

| Filtro | Regla |
|---|---|
| en cartera | sin acción y estado Libre |
| a vencer | sin acción, Libre y vencimiento ≥ hoy |
| vencidos | sin acción, Libre y vencimiento ≤ hoy |
| depositados, acreditados, ventanilla, rechazados | última acción igual |
| debitados | acción Debitado y cheque propio |
| utilizados | acción Usado |

"Vencido" no es un estado guardado: se calcula [script]. Que "Acreditar" se aplique solo a depositados y "Debitar" solo a propios es [inferido] de `obtenerChequesSegunAcciones`, que trae la lista de cheques elegibles según la acción. Una acción se puede eliminar desde el detalle de movimientos, lo que devuelve el cheque al estado anterior [inferido].

### Movimiento de caja y arqueo

```mermaid
stateDiagram-v2
    [*] --> Cargado: alta manual o automático (cobranza, pago, turno)
    Cargado --> Cargado: editar
    Cargado --> Eliminado: Eliminar
    Cargado --> Revertido: Revertir con motivo (contramovimiento)
    Cargado --> Arqueado: Arqueo de la caja con fecha ≥ movimiento
    Arqueado --> Cargado: Cancelar último arqueo
```

### Turno de caja del POS

```mermaid
stateDiagram-v2
    [*] --> Abierto: apertura (caja, punto de venta, usuario, monto de apertura)
    Abierto --> Abierto: ventas, devoluciones, egresos de efectivo
    Abierto --> Cerrado: cierre (efectivo contado, observaciones)
    Cerrado --> [*]
    note right of Cerrado
        diferencia = efectivo contado - efectivo esperado
        efectivo esperado = apertura + ventas en efectivo - devoluciones - egresos
    end note
```

Mientras un turno está abierto, cargar un movimiento manual en esa caja (desde Cajas o desde Movimiento de fondos) muestra: "Esta caja tiene un turno abierto en el Punto de Venta (PDV). El movimiento se registrará igual y no estará asociado al turno." [script]. O sea: los movimientos del turno se marcan con el turno, y los de afuera no entran en su arqueo.

## 5. Reglas de negocio y cálculos

1. **Saldo de caja y de entidad.** Saldo = saldo inicial + Σ ingresos − Σ egresos, en la moneda de la caja o entidad. La grilla de caja muestra saldo acumulado por fila [pantalla]. Ejemplo: saldo inicial 0, ingreso 50.000, egreso 12.000 → saldo 38.000.
2. **Saldo sin arquear.** Σ de movimientos posteriores al último arqueo [script]. Si es 0, el arqueo se rechaza con "No tiene saldos que consolidar." [script].
3. **Arqueo (cerrar caja).** Pide confirmación mostrando el importe total actual y el total sin consolidar; al confirmar, todos los movimientos hasta la fecha quedan sin edición y no se pueden agregar ni modificar movimientos **ni comprobantes** con fecha anterior al arqueo [script]. Es un cierre de período por caja, no un conteo de billetes: no pide el efectivo contado.
4. **Cancelar último arqueo.** Vuelve editables los movimientos posteriores al arqueo previo; solo se deshace el último [script].
5. **Eliminar o revertir.** Eliminar borra el movimiento. Revertir pide motivo obligatorio y anula [script]; que genere un contramovimiento visible es [inferido].
6. **Moneda.** Cada caja y entidad tiene una moneda; un movimiento en otra moneda exige tipo de cambio > 0 [script]. En movimiento de fondos entre cuentas de distinta moneda se lee la moneda de ambas puntas y se pide un tipo de cambio [script]. Ejemplo: 100 USD de banco en dólares a caja en pesos con TC 1.000 → egreso 100 USD, ingreso 100.000 ARS [inferido].
7. **Fecha.** No se aceptan fechas posteriores al año corriente en caja [script]. Una caja o entidad inactiva no se puede usar desde su fecha de baja [script].
8. **Desactivar caja.** Bloqueado si alguna condición de venta la usa para la cobranza automática [script].
9. **Cheque.** Importe > 0; el vencimiento por defecto es cobro + 30 días [script] (los cheques de pago diferido vencen a los 30 días de la fecha de pago, Ley de Cheques 24.452 [inferido, a confirmar con el contador]).
10. **Turno PDV.** Efectivo esperado = Monto de apertura + Ventas en efectivo − Devoluciones − Egresos [pantalla]. Diferencia de caja = efectivo contado − esperado [inferido por el signo de la columna]. Total cobrado = Total detalle − Total pendiente; Total ingresos = Total cobrado + Total pendiente [script]. Las notas de crédito restan en el detalle de ingresos [script]. Si el efectivo calculado da negativo se muestra 0 [script]. Ejemplo: apertura 10.000, ventas en efectivo 85.000, devolución 5.000, egreso (pago de flete) 3.000 → esperado 87.000; se cuentan 86.500 → diferencia −500.
11. **Condición de venta con cobranza automática.** Al facturar con esa condición se genera la cobranza y el movimiento en la caja o banco configurados [pantalla]. El POS usa estas condiciones como "medios de cobro"; "Visible POS offline" decide cuáles aparecen en el POS sin conexión [pantalla].

## 6. Llamadas al servidor

| Método | Qué hace | Qué toca |
|---|---|---|
| `bancose.aspx/guardar` | Alta o edición de entidad (tipo, banco base, moneda, nro/nombre, activo, saldo inicial, contacto, cuenta contable) | Entidad |
| `bancos.aspx/delete`, `getResults`, `export` | Baja, listado, Excel | Entidad |
| `cajase.aspx/guardar` | Alta o edición de movimiento de caja | Movimiento, saldo, asiento |
| `cajase.aspx/CajaEnUsoDesdePdv` (GET) | ¿La caja tiene turno abierto? | Lectura |
| `cajase.aspx/obtenerCajas` | Cajas para el combo | Lectura |
| `cajase.aspx/GenerarAsientosContables` | Genera el asiento del movimiento | Contabilidad |
| `cajase.aspx/guardarConcepto`, `eliminarConcepto`, `ObtenerConceptosCaja`, `ObtenerSelectConceptos` | ABM de conceptos | Concepto |
| `cajase.aspx/subirImagenes`, `eliminarFoto` | Foto del comprobante | Archivo |
| `caja.aspx/guardarCaja`, `eliminarCaja`, `getCajas` | ABM de cajas | Caja |
| `caja.aspx/getResults`, `export` | Listado y Excel de movimientos (con saldo sin arquear y total) | Lectura |
| `caja.aspx/delete` (id, motivo) | Eliminar movimiento | Movimiento |
| `caja.aspx/revertir` (id, motivo) | Revertir movimiento | Movimiento |
| `caja.aspx/ObtenerTotalSinConsolidar` | Saldo pendiente de arqueo | Lectura |
| `caja.aspx/cerrarCajas` (idCaja) | Arqueo: bloquea lo anterior | Movimientos, fecha de cierre |
| `caja.aspx/obtenerFechaCierre` | Último y anterior arqueo | Lectura |
| (cancelar arqueo, desde `abrirCajas`) | Deshace el último arqueo | Fecha de cierre |
| `chequese.aspx/guardar` | Alta o edición de cheque | Cheque |
| `chequese.aspx/isAbleToEdit` | ¿Se puede editar? (código comentado) | Lectura |
| `chequese.aspx/eliminarFoto` | Foto | Archivo |
| `cheques.aspx/delete`, `getResults`, `export` | Baja, listado viejo, Excel | Cheque |
| API v2 `cheques/GetPageWithFilters`, `cheques/GetCalendar`, `cheques/export` | Listado, calendario, Excel | Lectura |
| `cheques.aspx/guardarAccion` (accion, idCheques, fecha, idBanco, idCaja, tipoDeCambio) | Aplica una acción a varios cheques | Cheque, banco o caja, asiento |
| `cheques.aspx/cargarEntidadAccion`, `getResultsAccion` | Lee una acción y el historial de un cheque | Lectura |
| `cheques.aspx/deleteAccion` | Borra una acción | Cheque, banco o caja |
| `cheques.aspx/obtenerChequesSegunAcciones` (accion) | Cheques elegibles para la acción | Lectura |
| `cheques.aspx/guardarFechaMovimiento` | Cambia la fecha de una acción | Acción |
| `cheques.aspx/verificarMonedaCheque` (GET) | Moneda del cheque | Lectura |
| `movimientoDeFondose.aspx/guardar` | Alta o edición de transferencia | Dos movimientos (origen y destino) |
| `movimientoDeFondose.aspx/CajaEnUsoDesdePdv`, `obtenerEntidades`, `obtenerMonedaBanco` | Turno abierto, combos, moneda de cada punta | Lectura |
| `movimientoDeFondos.aspx/delete`, `getResults`, `export` | Baja, listado, Excel | Transferencia |
| `bancosDetalle.aspx/guardar`, `obtenerEntidades`, `getCategories`, `guardarCategoria`, `eliminarCategoria`, `delete` | Movimiento bancario manual y categorías | Movimiento bancario |
| `DetalleBancario.aspx/getResults`, `export` | Listado de movimientos bancarios | Lectura |
| `importar.aspx/leerArchivoCSVMovBancarios`, `RealizarImportacionMovBancarios` | Validar y grabar el CSV | Movimientos bancarios |
| `turnos-pdv.aspx/getResults`, `export`, `ObtenerDetalle` (GET) | Listado y detalle de turnos | Lectura |
| `ventas-por-pdv-mensual.aspx/getResults`, `getResultGrafico`, `export` | Reporte de ventas por punto de venta | Lectura |
| `flujoIngresosEgresos.aspx/getResults`, `utilidad.aspx/getResults` | Saldos de liquidez y liquidez anual | Lectura |
| `condicionesVentase.aspx/guardar` (incluye `visiblePOS`, `cobranzaAutomatica`, `idCaja`, `idBanco`, `formaDePago`) | Condición de venta | Configuración |

Ninguno de estos métodos se llamó: se leyeron en los scripts.

## 7. Permisos

Permisos de usuario de Contabilium que gobiernan el módulo [pantalla, relevado antes]:

| Permiso | Alcance |
|---|---|
| Administrar bancos | Entidades |
| Administrar cajas | Movimientos de caja |
| Configurar cajas | Alta, baja y edición de cajas y conceptos |
| Arquear Cajas | Arqueo y cancelar arqueo |
| Administrar cheques | Cheques y acciones |
| Administrar movimientos de fondos | Transferencias |
| Movimientos bancarios | Listado y alta manual |
| Crear / Modificar / Eliminar Movimientos Bancarios, Cajas y de Fondo | Habilitan cada botón por separado; en la grilla de caja los botones Editar y Eliminar se deshabilitan con el texto "Esta opcion se encuentra deshabilitada" [script] |

Del POS [ayuda, ver 2.9]: permiso "POS Offline" para entrar a la app, "Modificar precios", "Seleccionar vendedor" y "Desc. Máx." por usuario; los usuarios con acceso total tienen todo; el turno lo cierra quien lo abrió o un administrador, y solo un administrador ve los movimientos de otros usuarios.

## 8. Efectos en otros módulos

| Origen | Efecto |
|---|---|
| Cobranza (efectivo, transferencia, tarjeta) | Ingreso en la caja o entidad elegida; aparece en Movimientos bancarios con acción "Cobranza" [pantalla] |
| Cobranza con cheque de terceros | Alta del cheque en cartera (estado Libre) [inferido; ver 03] |
| Pago a proveedor | Egreso en caja o entidad; con cheque de terceros lo marca Usado; con cheque propio lo emite [inferido; ver 04] |
| Factura con condición de venta con cobranza automática | Genera cobranza y movimiento en la caja o banco de la condición [pantalla] |
| Acción de cheque | Depositar/Debitar → entidad; Ventanilla → caja; Rechazar → reversa y deuda del cliente [inferido] |
| Movimiento de fondos | Egreso en origen e ingreso en destino; acción "Mov. de fondo" en bancos |
| Arqueo | Bloquea movimientos y comprobantes con fecha anterior (cruza con facturación y compras) [script] |
| Turno PDV | Ventas y egresos del POS impactan en la caja del turno |
| Contabilidad | Cada movimiento genera asiento (GenerarAsientosContables); en Plan Pro la contabilidad está bloqueada [ver 07] |

## 9. Comparación con nuestro sistema

Hoy no hay tesorería ni POS: estaban fuera de alcance de la fase 1. Lo que existe y sirve de base:

- `apps/sales/models.py` → `Payment` (pago de un `SalesDocument`): medio (Mercado Pago, Transferencia, Efectivo, Cuenta corriente, Saldo a favor, Otro), monto, estado (Pendiente, Confirmado, Rechazado, Devuelto), fecha, referencia externa, comprobante adjunto. No dice **dónde** entró la plata (no hay caja ni cuenta).
- `apps/sales/payments.py`: definición única de "cobrado" (suma de pagos confirmados ≥ total, o ML pagado).
- `apps/wholesale/payments.py`: cobro en efectivo en el local de pedidos mayoristas (`cash_pending`, `mark_cash_collected`: Despacho marca que cobró al entregar, queda auditado) y confirmación de transferencias con comprobante.
- `apps/wholesale/models.py`: `CustomerBalance`, libro de saldo a favor solo de altas y usos (buen patrón para un libro de movimientos de caja).
- `apps/sales/manual.py`: pedidos manuales (canal `manual`), base posible para la venta de mostrador.
- `apps/accounts/roles.py`: roles Administrador, Depósito, Ventas, Vendedor con permisos Django.
- `apps/audit`: auditoría de acciones, que reemplaza el "motivo" de Contabilium con algo más completo.

| Funcionalidad de Contabilium | Estado | Dónde |
|---|---|---|
| Entidades (bancos, billeteras) con moneda y saldo inicial | Nuevo | `apps/treasury` (nueva) |
| Cajas con moneda, activo y fecha de baja | Nuevo | `apps/treasury` |
| Movimientos de caja manuales con concepto, medio y foto | Nuevo | `apps/treasury` (reusar la validación de archivos de `apps/wholesale/payments.py`) |
| Impacto automático de cobros en caja o cuenta | Adaptar | `Payment` necesita una FK a la cuenta de tesorería; `mark_cash_collected` y la confirmación de transferencia deberían generar el movimiento |
| Arqueo (cierre de período por caja) y cancelar el último | Nuevo | `apps/treasury` |
| Revertir con motivo | Adaptar | Contramovimiento + `apps/audit` |
| Movimiento de fondos entre cuentas | Nuevo | `apps/treasury` |
| Movimientos bancarios manuales | Nuevo | `apps/treasury` |
| Importador de extracto bancario | Nuevo (opcional) | `apps/treasury` |
| Conciliación bancaria | No existe en Contabilium; podría ser propia más adelante | |
| Cheques y acciones | Nuevo, baja prioridad (ver 11) | `apps/treasury` |
| Turnos de caja del local | Nuevo | `apps/treasury` o `apps/pos` |
| Venta de mostrador (POS) | Nuevo; se apoya en `apps/sales/manual.py`, `apps/pricing` y `apps/inventory` | `apps/pos` |
| Factura con CAE desde el mostrador | Depende de 01-facturación (hoy la factura se hace en Contabilium) | |
| Reportes de saldos y turnos | Nuevo | `apps/reports` |
| Permisos | Adaptar | `apps/accounts/roles.py`: permisos `treasury.*` y `pos.*` |

## 10. Fuera de alcance y descartes

| Qué | Por qué |
|---|---|
| Multimoneda y tipo de cambio por movimiento | Deutsch opera en pesos. Dejar el campo moneda fijo en ARS y no armar cotizaciones (ver 07) |
| Asientos contables por movimiento | La contabilidad la lleva el contador; alcanza con exportar movimientos con su cuenta (ver 07) |
| Centro de costo por movimiento | No se usa hoy; se agrega si el contador lo pide |
| POS offline con sincronización | Complejo (cola local, conflictos de numeración y stock). El local tiene internet; si se corta, se anota en papel y se carga después |
| 3 ventas simultáneas, guardado ante apagones | Lujo de app de escritorio; en web el borrador se guarda en el servidor |
| Print Service y gaveta por software | Se imprime desde el navegador a la térmica (58 u 80 mm) con una plantilla HTML; la gaveta se abre por la impresora |
| QR de Mercado Pago integrado en el POS | Primera versión: el cajero elige "Mercado Pago" y anota la operación; integrar la API de QR después |
| Calendario de cheques | Con pocos cheques alcanza un listado ordenado por vencimiento |
| Importador CSV de movimientos bancarios en la primera entrega | Útil recién cuando se quiera conciliar; se deja para una segunda etapa |
| Arqueo que bloquea comprobantes de otros módulos | Demasiado acoplado; nuestro cierre bloquea solo movimientos de esa caja |
| Las reglas de "Visible POS offline" y "cobranza automática" por condición de venta | Lo reemplaza una tabla simple de medios de cobro del POS con su cuenta de destino |

## 11. Preguntas abiertas

| # | Pregunta | Para | Recomendación |
|---|---|---|---|
| 1 | ¿El local de Deutsch vende al público (minorista) en mostrador, o solo entrega pedidos mayoristas y cobra el efectivo? | Deutsch | Si hay mostrador minorista, el POS es prioridad; si no, alcanza con caja + turnos para los cobros en el local |
| 2 | ¿Cómo factura hoy el mostrador: Contabilium web, la app PDV (no está contratada) o talonario/controlador fiscal? | Deutsch | Confirmar antes de diseñar el POS; nuestro POS debería emitir factura B electrónica (depende de 01) |
| 3 | ¿Reciben cheques (de clientes mayoristas) o emiten cheques a proveedores? ¿Cuántos por mes? | Deutsch | Si son pocos, posponer el submódulo de cheques y registrarlos como "Otro" con referencia |
| 4 | ¿Cuántas cajas físicas hay y cuántas personas cobran? ¿Una caja por turno o compartida? | Deutsch | Una caja por mostrador, un turno abierto por caja a la vez |
| 5 | ¿Quieren cierre "a ciegas" (el cajero no ve el efectivo esperado antes de contar)? | Deutsch | Sí: mejora el control. Contabilium muestra los totales durante el turno |
| 6 | ¿Qué cuentas bancarias y billeteras hay (banco, Mercado Pago, Pago Nube) y desde cuándo hay que tomar saldos iniciales? | Deutsch / contador | Arrancar con saldo inicial a una fecha de corte y no migrar historial |
| 7 | ¿El contador necesita los movimientos de caja y banco exportados con cuenta contable? ¿En qué formato? | Contador | Export CSV con fecha, cuenta, concepto, ingreso, egreso, comprobante |
| 8 | ¿Las diferencias de caja se imputan a una cuenta de "Diferencias de caja" o se le descuentan al cajero? | Deutsch / contador | Registrar la diferencia como movimiento propio con concepto "Diferencia de caja" y dejar la política afuera del sistema |
| 9 | Contabilium bloquea comprobantes con fecha anterior al arqueo. ¿Hace falta eso en nuestro sistema? | Contador | No; bloquear solo los movimientos de la caja arqueada |
| 10 | Sobre el revertir de Contabilium: ¿genera contramovimiento visible o marca el original? [inferido] | Prueba controlada en una cuenta de prueba (no en la real) | Nosotros: siempre contramovimiento, nunca borrar |

## 12. Tickets propuestos

### T1. Tesorería base: cuentas, movimientos y saldos (L)

**Alcance:** app `apps/treasury` con `Account` (tipo caja, banco o billetera; nombre; moneda fija ARS; saldo inicial y fecha de saldo inicial; activa y fecha de baja), `CashConcept` (catálogo) y `Movement` (cuenta, fecha, ingreso o egreso, importe > 0, concepto, medio, referencia, foto, observaciones, origen, documento relacionado opcional, usuario, estado). Libro de solo altas: corregir es revertir con motivo (contramovimiento enlazado), nunca editar un movimiento cerrado ni borrar. Transferencia entre cuentas (movimiento de fondos) que genera dos movimientos atómicos. Pantallas: lista de cuentas con saldo actual, movimientos por cuenta con filtros (tipo, período, concepto) y saldo acumulado, alta de movimiento y de transferencia, export CSV. Permisos `treasury.view`, `treasury.add_movement`, `treasury.revert_movement`, `treasury.manage_accounts`, asignados en `apps/accounts/roles.py`.

**Criterios de aceptación:**
- Saldo de una cuenta = saldo inicial + ingresos − egresos; un test con saldo inicial 0, ingreso 50.000 y egreso 12.000 da 38.000.
- No se puede grabar importe ≤ 0, fecha futura, ni usar una cuenta inactiva con fecha ≥ su fecha de baja.
- Transferencia con origen igual a destino se rechaza; una transferencia válida deja −X en origen y +X en destino en la misma transacción (si falla una, no queda ninguna).
- Revertir pide motivo, crea el contramovimiento, deja el saldo como antes y queda en `apps/audit`.
- Sin permiso, los botones no aparecen y la URL devuelve 403.

**Dependencias:** ninguna. **Tamaño:** L.

### T2. Cobros que impactan en tesorería (M)

**Alcance:** agregar a `Payment` la cuenta de destino (FK a `treasury.Account`, opcional) y una tabla de medios de cobro → cuenta por defecto (Efectivo → caja del local, Transferencia → banco, Mercado Pago → cuenta Mercado Pago). Al confirmar un pago (`apps/wholesale/payments.py`: confirmación de transferencia y `mark_cash_collected`; pagos de pedidos manuales) se crea el `Movement` de ingreso enlazado; al pasar a Devuelto o Rechazado, el contramovimiento. Los pagos de Tiendanube y Mercado Libre **no** generan movimiento en la primera versión (la plata se liquida en las billeteras; ver T4).

**Criterios de aceptación:**
- Marcar como cobrado un pedido mayorista en efectivo de $100.000 crea un ingreso de $100.000 en la caja del local, con link al pedido.
- Confirmar el mismo pago dos veces no duplica el movimiento (idempotente).
- Devolver un pago confirmado crea el egreso enlazado y el saldo vuelve al valor anterior.
- Un test cubre cada medio con su cuenta por defecto.

**Dependencias:** T1. **Tamaño:** M.

### T3. Turnos de caja y arqueo del local (M)

**Alcance:** `CashShift` (caja, usuario, apertura con monto y origen de la base, cierre con efectivo contado y observaciones, estado Abierto o Cerrado). Un turno abierto por caja a la vez. Mientras está abierto, los movimientos de esa caja se asocian al turno; si alguien carga un movimiento manual en una caja con turno abierto, avisa como Contabilium. Cierre a ciegas opcional (preferencia). Al cerrar: efectivo esperado = apertura + ingresos en efectivo − devoluciones − egresos; diferencia = contado − esperado; si la diferencia ≠ 0 se registra un movimiento "Diferencia de caja". Arqueo: bloquea los movimientos del turno cerrado; el administrador puede reabrir solo el último turno, con motivo. Reporte de turnos con los filtros de Contabilium (fechas, estado, caja, usuario) y detalle (apertura, totales por medio, ingresos por tipo, egresos, esperado, contado, diferencia), con impresión en formato ticket de 80 mm. Mail opcional del cierre a una lista de casillas.

**Criterios de aceptación:**
- No se puede abrir un segundo turno en una caja con turno abierto.
- Ejemplo del documento: apertura 10.000, ventas en efectivo 85.000, devolución 5.000, egreso 3.000, contado 86.500 → esperado 87.000, diferencia −500 y un movimiento de egreso de 500 con concepto "Diferencia de caja".
- Lo cierra quien lo abrió o un usuario con `treasury.close_any_shift`.
- Tras cerrar, editar o revertir un movimiento del turno devuelve error; reabrir el último turno (con motivo) lo permite y queda auditado.
- El reporte filtra por fecha, estado, caja y usuario, y su total coincide con la suma de movimientos del turno.

**Dependencias:** T1, T2. **Tamaño:** M.

### T4. Bancos y billeteras: movimientos e importación de extracto (M, segunda etapa)

**Alcance:** movimientos bancarios manuales con categoría (comisiones, impuesto a los débitos y créditos, retenciones), importador CSV con el formato de 11 columnas de Contabilium adaptado (validar todo, mostrar OK y ERROR por fila, grabar solo si no hay errores) y una conciliación simple: marcar movimientos del sistema como conciliados contra líneas del extracto, que Contabilium no tiene. Reporte de saldos de liquidez (ingresos, egresos y total por cuenta entre fechas) y liquidez mensual del año.

**Criterios de aceptación:**
- Un CSV con una fila mal formada no graba ninguna fila y muestra el error en esa fila.
- Importar dos veces el mismo extracto no duplica (clave por cuenta, fecha, importe y referencia).
- El reporte de saldos de liquidez suma igual que los saldos de las cuentas al cierre del período.

**Dependencias:** T1. **Tamaño:** M.

### T5. Punto de venta web para el local (XL, sujeto a las preguntas 1 y 2)

**Alcance:** pantalla de mostrador en el panel (navegador, pensada para pantalla táctil y lector de códigos de barras como teclado): requiere turno abierto (T3); búsqueda por SKU, código de barras o nombre con stock del depósito del local; carrito con cantidad, % de bonificación por ítem con tope por usuario (como "Desc. Máx."; si lo supera pide autorización de un administrador) y precio editable solo con permiso; descuento o recargo global; cliente por defecto Consumidor Final; cobro con uno o varios medios (efectivo con vuelto, débito, crédito, transferencia, Mercado Pago) que impactan vía T2; devolución o cambio con ítems en negativo que generan la nota de crédito y el reingreso de stock; ticket térmico desde el navegador. Crea un `SalesDocument` del canal `manual` (o un canal `local` nuevo) y descuenta stock según la regla de oro vigente. La factura B con CAE depende del ticket de facturación de 01.

**Criterios de aceptación:**
- Sin turno abierto, el POS no deja vender y ofrece abrirlo.
- Una venta de 2 ítems pagada en parte en efectivo y en parte con débito deja un `SalesDocument` cobrado, dos `Payment` confirmados, dos movimientos en sus cuentas y el stock del local descontado.
- Un descuento por encima del tope del usuario no se aplica sin la autorización de un administrador.
- Un cambio por un producto de igual valor deja saldo cero, la NC enlazada y el stock correcto de ambos productos.
- El cierre del turno muestra la venta en los totales por medio y por tipo de comprobante.

**Dependencias:** T1, T2, T3; facturación (01); inventario (06). **Tamaño:** XL.

### T6. Cheques (S a M, solo si la pregunta 3 lo justifica)

**Alcance:** cartera de cheques propios y de terceros (banco, número, librador, importe, fechas de emisión, cobro y vencimiento, foto) con las acciones Depositar (cuenta), Acreditar, Cobrar por ventanilla (caja), Debitar (propios), Rechazar y Usar en pago, cada una con fecha y su movimiento en T1; historial de acciones por cheque; filtros en cartera, a vencer, vencidos y por acción; alerta de vencimiento con `apps/alerts`.

**Criterios de aceptación:**
- Cada acción solo se ofrece a los cheques elegibles (Acreditar solo depositados, Debitar solo propios) y aplica a varios a la vez.
- Depositar y luego acreditar un cheque de $200.000 deja un ingreso de $200.000 en la cuenta bancaria; rechazarlo genera el contramovimiento.
- "Vencido" se calcula y no se guarda; el filtro "a vencer" muestra los libres con vencimiento ≥ hoy.

**Dependencias:** T1. **Tamaño:** M.
