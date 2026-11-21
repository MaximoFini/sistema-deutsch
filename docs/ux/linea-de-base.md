# M10 Fase A y B: qué se construyó y qué quedó cancelado

Fecha: 2026-11-21. Tickets: DDEV-68 (M10-01), DDEV-69 (M10-02), DDEV-72 (M10-04), DDEV-74 (M10-05).

## Decisión del 21/11/2026

Todo lo que dependía de que **Deutsch** hiciera algo para el front quedó **cancelado por ahora**: pruebas cronometradas con personas, card sorting, prueba de árbol, prueba del prototipo, aprobaciones de grupos/nombres y de retención. El front se construyó con lo que ya estaba decidido en `propuesta-front.md`, detrás del interruptor por usuario (nadie ve el diseño nuevo hasta activarlo).

| Ticket | Se construyó | Cancelado por ahora (dependía de Deutsch) |
|---|---|---|
| DDEV-68 | Registro de uso sin datos personales, panel `/metricas/`, retención de 180 días, apagado por `.env`, comando `linea_de_base` (avisos por tipo + tiempos de Hoy/Pedidos/Preparar/Despacho) | Tareas por rol acordadas con Deutsch y corridas con sus usuarios; mediciones en una computadora de Deutsch; metas numéricas fijadas con el equipo; aprobación de retención y acceso |
| DDEV-69 | Grupos y nombres de la barra lateral tomados de `propuesta-front.md` §3.2, en un solo archivo (`apps/core/navigation.py`) | Card sorting, prueba de árbol, prototipo clickeable probado con personas, informe de decisiones y aprobación antes de la Fase B |
| DDEV-72 | Tokens únicos (panel + tienda), prueba automática de contraste, Source Sans 3, logo y favicon, densidades, biblioteca de componentes con tests, chip de estado para todos los estados, alto contraste y tamaño de letra por usuario, página de estilo `/estilo/` | Validación de contraste y densidades con el prototipo junto a usuarios |
| DDEV-74 | Registro único de navegación, esqueleto nuevo con interruptor por usuario, buscador global con `/` y Ctrl/⌘+K | Prueba «≥ 80 % de las tareas encontrar X en ≤ 15 s» con personas |

## Si más adelante se retoman las pruebas

- **Grupos y nombres:** se cambian solo en `apps/core/navigation.py` (etiqueta, grupo, orden, palabras clave del buscador).
- **Metas:** el panel de métricas ya junta pantallas más usadas, tiempos (mediana y 95 %), búsquedas sin resultado, formularios rechazados y lectura de avisos. Sirve como línea de base automática desde el día en que se publique.
- **Tareas por rol para una prueba futura** (borrador, sin acordar con Deutsch): Depósito «armá una tanda con los pedidos más urgentes», «despachá 3 pedidos y cobrá el efectivo»; Ventas «respondé la pregunta más antigua», «buscá el pedido de la clienta X y decime cuándo se despacha»; Vendedor «cargá un pedido para el cliente Y»; Administrador «aprobá un cliente», «encontrá por qué falló la integración con Tiendanube».

## Cómo correr la línea de base automática

```
uv run python manage.py linea_de_base --email <usuario interno>
```

Imprime la tabla de avisos de los últimos 30 días y el tiempo del servidor de Hoy, Pedidos, Preparar y Despacho en la máquina donde se corre (no incluye la red ni el navegador).
