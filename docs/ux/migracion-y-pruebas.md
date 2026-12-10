# Migración gradual y pruebas con usuarios reales (DDEV-94)

**Estado:** diseño nuevo activo por defecto (v2). Cada usuario puede volver al anterior con un clic (Preferencias o menú de usuario); no hay que migrar datos.

**Migrado al diseño común:** Hoy, Pedidos, Avisos, Mercado Libre (preguntas, mensajes, reclamos, respuestas), Catálogo (lista, sin vincular, calidad, stock por canal), Mayoristas (clientes, pedidos, faltantes), Reportes (resumen), Integraciones, Usuarios, Auditoría, Preparar, Tandas, Despacho.
**Sin migrar (siguen funcionando igual):** invitaciones y configuración de mayoristas, emails salientes, resto de reportes, transportes.

**Orden sugerido para el piloto**
1. Semana 1: Depósito usa Preparar/Despacho; Ventas usa Pedidos y Preguntas.
2. Semana 2: Administración con Reportes y Auditoría. Se cierra la versión anterior para quien no la necesite.
3. Semana 3: se retira el diseño anterior de las pantallas ya migradas.

**Pruebas con usuarios** (a coordinar con Deutsch): 5 personas (1 por rol + 1 externa), 5 tareas por persona (responder la pregunta más vieja, armar una tanda, vincular una publicación, aprobar un mayorista, buscar un cambio en Auditoría). Se mide: tiempo, errores y «¿qué hubieras esperado?». Las métricas de uso (DDEV-81) ya registran los pasos.
