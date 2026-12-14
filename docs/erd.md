# Diagrama de entidades (núcleo M0 y reemplazo de Contabilium M11)

Fuente: modelos en `apps/*/models.py`. Convenciones y razones en [`specs/base-sistema/design.md` §3](../specs/base-sistema/design.md).

```mermaid
erDiagram
    Product ||--o{ Variant : "tiene"
    Variant ||--o{ StockLevel : "stock en"
    Warehouse ||--o{ StockLevel : "contiene"
    Variant ||--o{ StockMovement : "mueve"
    Warehouse ||--o{ StockMovement : "en"
    PriceList ||--o{ PriceListItem : "contiene"
    Variant ||--o{ PriceListItem : "precio con vigencia"
    PriceList |o--o{ Customer : "lista asignada"
    Customer ||--o{ Address : "domicilios"
    Customer |o--o{ SalesDocument : "compra"
    Channel ||--o{ SalesDocument : "origen"
    SalesDocument ||--o{ SalesLine : "líneas"
    Variant |o--o{ SalesLine : "vende"
    SalesDocument ||--o{ Payment : "pagos"
    SalesDocument ||--o{ Shipment : "envíos"
    SalesDocument |o--o{ SalesDocument : "relacionado (devolución, futura factura)"
    Channel ||--o{ ExternalRef : "IDs externos de cualquier entidad"
    Channel ||--o| ChannelCredential : "credencial cifrada"
    Channel ||--o{ ChannelWriteSwitch : "interruptor stock / precio"
    Channel ||--o{ InboundEvent : "eventos recibidos"
    Channel ||--o{ SyncRun : "conciliaciones"
    User ||--o{ AuditLog : "acciones"
    AlertType ||--o{ Alert : "alertas"
    Alert ||--o{ AlertReceipt : "por usuario"
    User ||--o{ AlertReceipt : "recibe"

    Product { string name  string category  bool is_active }
    Variant { string sku UK  string barcode UK  json attributes  int weight_g }
    StockLevel { decimal on_hand  decimal reserved }
    StockMovement { string kind  decimal quantity  string affects  string source }
    PriceListItem { decimal price  decimal vat_rate  datetime valid_from }
    Customer { string kind  string tax_id  string vat_condition  bool credit_enabled }
    SalesDocument { string doc_type  int number  string status  decimal total  json fiscal }
    ExternalRef { string external_id  int object_id }
    InboundEvent { string topic  string dedupe_key UK  string status  int attempts }
    DataSource { string data_type UK  string source }
```

`DataSource` (fuente de verdad por tipo de dato) no tiene relaciones: la consultan los servicios antes de escribir.

## Reemplazo de Contabilium (M11)

Fuente: `apps/accounting`, `apps/pricing`, `apps/catalog`, `apps/customers`, `apps/inventory`. Diseño en [`specs/reemplazo-contabilium/design.md`](../specs/reemplazo-contabilium/design.md).

```mermaid
erDiagram
    Variant ||--o{ VariantCost : "costo con historial"
    Variant ||--o| VariantPricing : "rentabilidad e IVA"
    PriceList |o--o{ PriceList : "lista automática sobre una base"
    Rubro |o--o{ Rubro : "subrubro"
    Rubro |o--o{ Product : "clasifica"
    User |o--o{ Customer : "vendedor asignado"
    User |o--o{ SalesDocument : "vendedor del documento"
    SalesLine { decimal unit_cost "costo al momento de la venta" }
    Customer ||--o{ Quote : "presupuestos"
    Quote ||--o{ QuoteLine : "líneas sin stock"
    Quote |o--o| SalesDocument : "pedido generado al convertir"
    Customer ||--o{ DeliveryNote : "remitos X"
    DeliveryNote ||--o{ DeliveryNoteLine : "líneas sin precio"
    SalesDocument |o--o{ DeliveryNote : "remitos del pedido"
    SalesLine |o--o{ DeliveryNoteLine : "lo ya remitido"
    DocumentCounter { string key "quote, remito-<punto de venta>" }
    Warehouse ||--o{ StockAdjustment : "ajustes"
    StockAdjustment ||--o{ StockAdjustmentLine : "líneas"
    Warehouse ||--o{ StockTransfer : "origen y destino"
    StockTransfer ||--o{ StockTransferLine : "líneas"
    Account |o--o{ Account : "cuenta madre (carpeta)"
    Account ||--o{ AccountRole : "cuenta por rol"
    CostCenter |o--o{ CostCenter : "ítem de un centro"
    CostCenter ||--o{ ChannelCostCenter : "canal asignado"
    JournalEntry ||--o{ JournalLine : "debe y haber"
    Account ||--o{ JournalLine : "imputa"
    CostCenter |o--o{ JournalLine : "solo cuentas de resultado"
    JournalEntry |o--o| JournalEntry : "revierte a"
    PendingAccountingEvent { string source_key "evento que no se pudo contabilizar" }
    AccountingSettings { date restriction_date  date fiscal_year_end }
    CompanySettings { string cuit  string vat_condition  int price_rounding }
    VariantCost { decimal cost  datetime valid_from  string source }
    JournalEntry { date date  string source_key  int version  bool is_manual }
```

`CompanySettings` y `AccountingSettings` son de fila única. `JournalEntry` + `source_key` + `version` es único: así el motor es idempotente.

## Tesorería (RC-11)

Fuente: `apps/treasury`. No tiene claves foráneas a ventas, mayorista ni contabilidad: el documento de origen se guarda como texto (`source_ref = payment:<id>`).

```mermaid
erDiagram
    TreasuryAccount ||--o{ Movement : "libro de solo altas"
    Concept |o--o{ Movement : "concepto"
    FundsTransfer ||--o{ Movement : "dos patas (egreso e ingreso)"
    TreasuryAccount ||--o{ FundsTransfer : "origen y destino"
    Movement |o--o| Movement : "contramovimiento (reverses)"
    TreasuryAccount ||--o{ CollectionRule : "medio de cobro a cuenta"
    TreasuryAccount ||--o{ StatementImport : "extractos importados"
    StatementImport ||--o{ StatementLine : "líneas"
    Movement |o--o| StatementLine : "conciliado con"
    TreasuryAccount { string kind "caja, banco o billetera"  decimal opening_balance  date opening_date }
    Movement { string direction "in o out"  decimal amount  string source_key "único: idempotencia de cobros" }
    StatementLine { decimal amount "con signo"  string dedupe_key "único por cuenta" }
```

Saldo de una cuenta = saldo inicial + ingresos − egresos (los contramovimientos cuentan como cualquier otro).

## Compras (RC-09)

Fuente: `apps/purchasing`. Los proveedores **no se mezclan con `Customer`**. El stock no se escribe desde acá: la compra llama a `apps.inventory.services.receive_purchase`, que solo actúa si el sistema es dueño del stock. Los costos van al historial `VariantCost` de RC-03.

```mermaid
erDiagram
    Supplier ||--o{ Purchase : "comprobantes"
    Supplier ||--o{ PurchaseOrder : "órdenes"
    PurchaseCategory |o--o{ Purchase : "categoría"
    Purchase ||--o{ PurchaseLine : "líneas (opcionales)"
    Purchase ||--o{ PurchaseIibb : "percepciones por jurisdicción"
    PurchaseOrder |o--o{ Purchase : "compras de la orden"
    PurchaseOrder ||--o{ PurchaseOrderLine : "líneas"
    PurchaseOrderLine |o--o{ PurchaseLine : "lo recibido"
    Variant |o--o{ PurchaseLine : "variante"
    Warehouse |o--o{ Purchase : "depósito"
    PurchaseLine ||--o{ StockMovement : "kind purchase (referencia genérica)"
    Variant ||--o{ VariantCost : "una fila por compra"
    Supplier { string tax_id "único si no está vacío"  decimal opening_balance  string vat_condition }
    Purchase { string doc_type "FCA NCA NDA FCB ... OTR"  string number "hasta 13"  decimal exchange_rate "mayor a 0"  decimal total  string status "active o voided"  bool effects_applied }
    PurchaseOrder { int number "correlativo"  datetime cancelled_at "estado derivado, no guardado" }
```

Restricciones: `(supplier, doc_type, number)` único; `exchange_rate > 0`; `(purchase, jurisdiction)` único con importe > 0. Saldo del proveedor = saldo inicial + facturas y ND − NC (× tipo de cambio), solo comprobantes vigentes.
