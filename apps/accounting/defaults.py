"""Plan de cuentas modelo, cuentas por rol, reglas de asiento y centros de costo iniciales.

Es la propuesta de docs/contabilium/07-contabilidad.md §5.3, §5.4 y §5.9. La carga una migración de datos y
queda apagada (`ACCOUNTING_ENABLED`) hasta que el contador la valide: todo se puede cambiar desde el panel.
"""

# código, nombre, admite asiento manual
PLAN = [
    ("1", "ACTIVO"),
    ("1.1", "Activo corriente"),
    ("1.1.01", "Caja y bancos"),
    ("1.1.01.01", "Caja local (pesos)"),
    ("1.1.01.02", "Caja chica"),
    ("1.1.01.03", "Banco cuenta corriente"),
    ("1.1.01.04", "Mercado Pago"),
    ("1.1.01.05", "Pago Nube"),
    ("1.1.01.06", "Valores a depositar"),
    ("1.1.02", "Créditos por ventas"),
    ("1.1.02.01", "Deudores por ventas"),
    ("1.1.02.02", "Deudores Mercado Libre"),
    ("1.1.02.03", "Deudores Tiendanube / pasarelas"),
    ("1.1.02.04", "Cheques rechazados"),
    ("1.1.02.05", "Previsión para incobrables (regularizadora)"),
    ("1.1.03", "Otros créditos"),
    ("1.1.03.01", "IVA crédito fiscal"),
    ("1.1.03.02", "IVA saldo a favor"),
    ("1.1.03.03", "Percepción IVA sufrida"),
    ("1.1.03.04", "Percepción IIBB sufrida"),
    ("1.1.03.05", "Retención IIBB sufrida"),
    ("1.1.03.06", "Retención Ganancias sufrida"),
    ("1.1.03.07", "ML cargos a documentar"),
    ("1.1.03.08", "Anticipos a proveedores"),
    ("1.1.03.09", "Retención IVA sufrida"),
    ("1.1.04", "Bienes de cambio"),
    ("1.1.04.01", "Mercaderías de reventa"),
    ("1.1.04.02", "Mercadería en tránsito / importaciones en curso"),
    ("1.2", "Activo no corriente"),
    ("1.2.01", "Bienes de uso"),
    ("1.2.01.01", "Instalaciones"),
    ("1.2.01.02", "Muebles y útiles"),
    ("1.2.01.03", "Equipos de computación"),
    ("1.2.01.04", "Amortizaciones acumuladas (regularizadora)"),
    ("2", "PASIVO"),
    ("2.1", "Pasivo corriente"),
    ("2.1.01", "Deudas comerciales"),
    ("2.1.01.01", "Proveedores"),
    ("2.1.01.02", "Cheques diferidos emitidos"),
    ("2.1.01.03", "Anticipos de clientes"),
    ("2.1.02", "Cargas fiscales"),
    ("2.1.02.01", "IVA débito fiscal"),
    ("2.1.02.02", "IVA a pagar"),
    ("2.1.02.03", "IIBB a pagar"),
    ("2.1.02.04", "Percepción IIBB a depositar"),
    ("2.1.02.05", "Retenciones a depositar"),
    ("2.1.02.06", "Impuesto a las ganancias a pagar"),
    ("2.1.03", "Remuneraciones y cargas sociales"),
    ("2.1.03.01", "Sueldos a pagar"),
    ("2.1.03.02", "Cargas sociales a pagar"),
    ("2.1.04", "Deudas bancarias y financieras"),
    ("2.1.04.01", "Préstamos bancarios"),
    ("2.1.04.02", "Tarjetas de crédito a pagar"),
    ("3", "PATRIMONIO NETO"),
    ("3.1", "Capital social"),
    ("3.2", "Ajuste de capital"),
    ("3.3", "Reserva legal"),
    ("3.4", "Resultados no asignados"),
    ("3.5", "Resultado del ejercicio"),
    ("4", "INGRESOS"),
    ("4.1", "Ventas"),
    ("4.1.01", "Ventas – Local"),
    ("4.1.02", "Ventas – Online (ML y Tiendanube)"),
    ("4.1.03", "Ventas – Mayorista"),
    ("4.1.04", "Devoluciones y bonificaciones sobre ventas (regularizadora)"),
    ("4.2", "Otros ingresos"),
    ("4.2.01", "Sobrantes de inventario"),
    ("4.2.02", "Sobrantes de caja"),
    ("4.3", "Resultados financieros positivos"),
    ("4.3.01", "Intereses ganados"),
    ("4.3.02", "Diferencia de cambio positiva"),
    ("4.4", "RECPAM"),
    ("5", "EGRESOS"),
    ("5.1", "Costo de mercadería vendida"),
    ("5.2", "Gastos de comercialización"),
    ("5.2.01", "Comisiones de venta (ML, Tiendanube, pasarelas)"),
    ("5.2.02", "Costo de envíos"),
    ("5.2.03", "Publicidad y marketing"),
    ("5.2.04", "Packaging y embalaje"),
    ("5.2.05", "Ingresos brutos"),
    ("5.3", "Gastos de administración"),
    ("5.3.01", "Sueldos y jornales"),
    ("5.3.02", "Cargas sociales"),
    ("5.3.03", "Alquileres"),
    ("5.3.04", "Servicios (luz, gas, internet, teléfono)"),
    ("5.3.05", "Honorarios profesionales"),
    ("5.3.06", "Software y sistemas"),
    ("5.3.07", "Gastos de limpieza y librería"),
    ("5.3.08", "Amortizaciones"),
    ("5.4", "Gastos financieros"),
    ("5.4.01", "Gastos bancarios"),
    ("5.4.02", "Impuesto a los débitos y créditos bancarios"),
    ("5.4.03", "Intereses perdidos"),
    ("5.4.04", "Diferencia de cambio negativa"),
    ("5.5", "Otros egresos"),
    ("5.5.01", "Faltantes de inventario"),
    ("5.5.02", "Mercadería dañada"),
    ("5.5.03", "Diferencias de caja"),
    ("5.5.04", "Deudores incobrables"),
    ("5.5.05", "Redondeo"),
    ("5.6", "Impuesto a las ganancias"),
]
# Las cuentas con hijas son carpetas. Las que solo usan los asientos automáticos no admiten asiento manual.
AUTOMATIC_ONLY = {"1.1.02.01", "1.1.02.02", "2.1.01.01", "2.1.02.01", "1.1.04.01", "5.1"}

# rol: (código de cuenta, descripción)
ROLES = {
    "deudores_por_ventas": ("1.1.02.01", "Deudores por ventas"),
    "deudores_mercado_libre": ("1.1.02.02", "Deudores Mercado Libre"),
    "ventas": ("4.1.02", "Ventas (por defecto; el canal o el producto la pisan)"),
    "devoluciones_sobre_ventas": ("4.1.04", "Devoluciones y bonificaciones sobre ventas"),
    "iva_debito_fiscal": ("2.1.02.01", "IVA débito fiscal"),
    "intereses_ganados": ("4.3.01", "Intereses ganados"),
    "anticipos_de_clientes": ("2.1.01.03", "Anticipos de clientes"),
    "proveedores": ("2.1.01.01", "Proveedores"),
    "iva_credito_fiscal": ("1.1.03.01", "IVA crédito fiscal"),
    "mercaderias": ("1.1.04.01", "Mercaderías"),
    "compra": ("1.1.04.01", "Cuenta de la compra (mercadería; la compra de un gasto la pisa)"),
    "gasto_por_defecto": ("5.3.04", "Gasto por defecto"),
    "anticipos_a_proveedores": ("1.1.03.08", "Anticipos a proveedores"),
    "cmv": ("5.1", "Costo de mercadería vendida"),
    "faltantes_de_inventario": ("5.5.01", "Faltantes de inventario"),
    "sobrantes_de_inventario": ("4.2.01", "Sobrantes de inventario"),
    "mercaderia_danada": ("5.5.02", "Mercadería dañada"),
    "caja": ("1.1.01.01", "Caja"),
    "banco": ("1.1.01.03", "Banco"),
    "mercado_pago": ("1.1.01.04", "Mercado Pago"),
    "valores_a_depositar": ("1.1.01.06", "Valores a depositar"),
    "cheques_diferidos_emitidos": ("2.1.01.02", "Cheques diferidos emitidos"),
    "cheques_rechazados": ("1.1.02.04", "Cheques rechazados"),
    "diferencias_de_caja": ("5.5.03", "Diferencias de caja (faltante)"),
    "sobrantes_de_caja": ("4.2.02", "Sobrantes de caja"),
    "gastos_bancarios": ("5.4.01", "Gastos bancarios"),
    "impuesto_debitos_creditos": ("5.4.02", "Impuesto a los débitos y créditos"),
    "percepcion_iva_sufrida": ("1.1.03.03", "Percepción IVA sufrida"),
    "percepcion_iibb_sufrida": ("1.1.03.04", "Percepción IIBB sufrida"),
    "percepcion_iibb_a_depositar": ("2.1.02.04", "Percepción IIBB a depositar"),
    "retencion_iibb_sufrida": ("1.1.03.05", "Retención IIBB sufrida"),
    "retencion_ganancias_sufrida": ("1.1.03.06", "Retención Ganancias sufrida"),
    "retencion_iva_sufrida": ("1.1.03.09", "Retención IVA sufrida"),
    "retencion_ganancias_a_depositar": ("2.1.02.05", "Retenciones a depositar (Ganancias)"),
    "retencion_iibb_a_depositar": ("2.1.02.05", "Retenciones a depositar (IIBB)"),
    "diferencia_de_cambio_positiva": ("4.3.02", "Diferencia de cambio positiva"),
    "diferencia_de_cambio_negativa": ("5.4.04", "Diferencia de cambio negativa"),
    "resultado_del_ejercicio": ("3.5", "Resultado del ejercicio"),
    "resultados_no_asignados": ("3.4", "Resultados no asignados"),
    "recpam": ("4.4", "RECPAM"),
    "ajuste_de_capital": ("3.2", "Ajuste de capital"),
    "ml_cargos_a_documentar": ("1.1.03.07", "ML cargos a documentar"),
    "redondeo": ("5.5.05", "Redondeo"),
    "comisiones_de_venta": ("5.2.01", "Comisiones de venta"),
    "costo_de_envios": ("5.2.02", "Costo de envíos"),
    "iva_a_pagar": ("2.1.02.02", "IVA a pagar"),
    "cuenta_elegida": (None, "Cuenta elegida en el movimiento (se pasa en cada evento)"),
    "cuenta_origen": (None, "Cuenta de origen de una transferencia (se pasa en cada evento)"),
    "cuenta_destino": (None, "Cuenta de destino de una transferencia (se pasa en cada evento)"),
}

D, H = "debit", "credit"
VAT = ("vat_21", "vat_10_5", "vat_27")


def _vat(side, role):
    return [{"side": side, "role": role, "component": c} for c in VAT]


# tipo de evento: (descripción, líneas)
RULES = {
    "sale_invoice": (
        "Factura de venta",
        [
            {"side": D, "role": "deudores_por_ventas", "component": "total"},
            {"side": H, "role": "ventas", "component": "net"},
            *_vat(H, "iva_debito_fiscal"),
            {"side": H, "role": "percepcion_iibb_a_depositar", "component": "perc_iibb"},
            {"side": D, "role": "cmv", "component": "cogs"},
            {"side": H, "role": "mercaderias", "component": "cogs"},
        ],
    ),
    "sale_credit_note": (
        "Nota de crédito de venta (devolución)",
        [
            {"side": D, "role": "devoluciones_sobre_ventas", "component": "net"},
            *_vat(D, "iva_debito_fiscal"),
            {"side": D, "role": "percepcion_iibb_a_depositar", "component": "perc_iibb"},
            {"side": H, "role": "deudores_por_ventas", "component": "total"},
            {"side": D, "role": "mercaderias", "component": "cogs"},
            {"side": H, "role": "cmv", "component": "cogs"},
        ],
    ),
    "sale_debit_note": (
        "Nota de débito de venta",
        [
            {"side": D, "role": "deudores_por_ventas", "component": "total"},
            {"side": H, "role": "intereses_ganados", "component": "net"},
            *_vat(H, "iva_debito_fiscal"),
        ],
    ),
    "marketplace_settlement": (
        "Liquidación de Mercado Libre / Mercado Pago",
        [
            {"side": D, "role": "mercado_pago", "component": "net_received"},
            {"side": D, "role": "ml_cargos_a_documentar", "component": "fees"},
            {"side": D, "role": "retencion_iibb_sufrida", "component": "ret_iibb"},
            {"side": H, "role": "deudores_mercado_libre", "component": "total"},
        ],
    ),
    "marketplace_fee_invoice": (
        "Factura de comisiones y envíos de Mercado Libre",
        [
            {"side": D, "role": "comisiones_de_venta", "component": "commission"},
            {"side": D, "role": "costo_de_envios", "component": "shipping"},
            *_vat(D, "iva_credito_fiscal"),
            {"side": H, "role": "ml_cargos_a_documentar", "component": "total"},
        ],
    ),
    "customer_receipt": (
        "Cobranza a cliente",
        [
            {"side": D, "role": "caja", "component": "cash"},
            {"side": D, "role": "banco", "component": "bank"},
            {"side": D, "role": "mercado_pago", "component": "mercado_pago"},
            {"side": D, "role": "valores_a_depositar", "component": "cheques"},
            {"side": D, "role": "retencion_iibb_sufrida", "component": "ret_iibb"},
            {"side": D, "role": "retencion_ganancias_sufrida", "component": "ret_gan"},
            {"side": D, "role": "retencion_iva_sufrida", "component": "ret_iva"},
            {"side": H, "role": "deudores_por_ventas", "component": "total"},
        ],
    ),
    "customer_advance": (
        "Anticipo (saldo a favor) de cliente",
        [
            {"side": D, "role": "banco", "component": "amount"},
            {"side": H, "role": "anticipos_de_clientes", "component": "amount"},
        ],
    ),
    "customer_advance_apply": (
        "Aplicación de un anticipo de cliente",
        [
            {"side": D, "role": "anticipos_de_clientes", "component": "amount"},
            {"side": H, "role": "deudores_por_ventas", "component": "amount"},
        ],
    ),
    "purchase_invoice": (
        "Factura de compra (mercadería, gasto o servicio)",
        [
            {"side": D, "role": "compra", "component": "net"},
            *_vat(D, "iva_credito_fiscal"),
            {"side": D, "role": "percepcion_iva_sufrida", "component": "perc_iva"},
            {"side": D, "role": "percepcion_iibb_sufrida", "component": "perc_iibb"},
            {"side": H, "role": "proveedores", "component": "total"},
        ],
    ),
    "supplier_payment": (
        "Pago a proveedor",
        [
            {"side": D, "role": "proveedores", "component": "total"},
            {"side": H, "role": "banco", "component": "bank"},
            {"side": H, "role": "caja", "component": "cash"},
            {"side": H, "role": "cheques_diferidos_emitidos", "component": "cheques"},
            {"side": H, "role": "retencion_ganancias_a_depositar", "component": "ret_gan"},
            {"side": H, "role": "retencion_iibb_a_depositar", "component": "ret_iibb"},
        ],
    ),
    "cash_expense": (
        "Egreso de caja sin comprobante",
        [
            {"side": D, "role": "cuenta_elegida", "component": "amount"},
            {"side": H, "role": "caja", "component": "amount"},
        ],
    ),
    "cash_income": (
        "Ingreso de caja sin comprobante",
        [
            {"side": D, "role": "caja", "component": "amount"},
            {"side": H, "role": "cuenta_elegida", "component": "amount"},
        ],
    ),
    "funds_transfer": (
        "Movimiento de fondos",
        [
            {"side": D, "role": "cuenta_destino", "component": "amount"},
            {"side": H, "role": "cuenta_origen", "component": "amount"},
        ],
    ),
    "bank_charges": (
        "Gastos e impuestos bancarios",
        [
            {"side": D, "role": "gastos_bancarios", "component": "fee"},
            {"side": D, "role": "iva_credito_fiscal", "component": "vat_21"},
            {"side": D, "role": "impuesto_debitos_creditos", "component": "tax"},
            {"side": H, "role": "banco", "component": "total"},
        ],
    ),
    "cheque_cleared": (
        "Cheque acreditado",
        [
            {"side": D, "role": "banco", "component": "amount"},
            {"side": H, "role": "valores_a_depositar", "component": "amount"},
        ],
    ),
    "cheque_rejected": (
        "Cheque rechazado",
        [
            {"side": D, "role": "cheques_rechazados", "component": "amount"},
            {"side": H, "role": "valores_a_depositar", "component": "amount"},
        ],
    ),
    "stock_shortage": (
        "Faltante de stock",
        [
            {"side": D, "role": "faltantes_de_inventario", "component": "amount"},
            {"side": H, "role": "mercaderias", "component": "amount"},
        ],
    ),
    "stock_surplus": (
        "Sobrante de stock",
        [
            {"side": D, "role": "mercaderias", "component": "amount"},
            {"side": H, "role": "sobrantes_de_inventario", "component": "amount"},
        ],
    ),
    "cash_close_shortage": (
        "Cierre de caja con faltante",
        [
            {"side": D, "role": "diferencias_de_caja", "component": "amount"},
            {"side": H, "role": "caja", "component": "amount"},
        ],
    ),
    "cash_close_surplus": (
        "Cierre de caja con sobrante",
        [
            {"side": D, "role": "caja", "component": "amount"},
            {"side": H, "role": "sobrantes_de_caja", "component": "amount"},
        ],
    ),
    "supplier_payment_fx": (
        "Pago a proveedor en dólares con diferencia de cambio",
        [
            {"side": D, "role": "proveedores", "component": "total"},
            {"side": D, "role": "diferencia_de_cambio_negativa", "component": "fx_loss"},
            {"side": H, "role": "diferencia_de_cambio_positiva", "component": "fx_gain"},
            {"side": H, "role": "banco", "component": "bank"},
        ],
    ),
    "vat_settlement": (
        "Cierre mensual de IVA",
        [
            {"side": D, "role": "iva_debito_fiscal", "component": "vat_debit"},
            {"side": H, "role": "iva_credito_fiscal", "component": "vat_credit"},
            {"side": H, "role": "percepcion_iva_sufrida", "component": "perc_iva"},
            {"side": H, "role": "iva_a_pagar", "component": "payable"},
        ],
    ),
    "fiscal_year_close": (
        "Cierre del ejercicio (resultados)",
        [
            {"side": D, "role": "ventas", "component": "sales"},
            {"side": H, "role": "cmv", "component": "cogs"},
            {"side": H, "role": "gasto_por_defecto", "component": "expenses"},
            {"side": H, "role": "resultado_del_ejercicio", "component": "result"},
        ],
    ),
}

# nombre del centro → ítem que se crea con él (Contabilium siempre trae un ítem por centro)
COST_CENTERS = ["General", "Local", "Online", "Mayorista"]
# código del canal → centro
CHANNEL_COST_CENTERS = {
    "manual": "Local",
    "mercadolibre": "Online",
    "tiendanube": "Online",
    "mayorista": "Mayorista",
}
