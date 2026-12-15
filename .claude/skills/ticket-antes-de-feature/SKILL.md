---
name: ticket-antes-de-feature
description: Usala siempre que en el chat te pidan construir, agregar, cambiar o rediseñar una funcionalidad, pantalla, regla de negocio o integración de sistema-deutsch, antes de escribir código. Verifica que la tarea esté planificada como ticket en Plane (proyecto DDEV) y, si no lo está, le propone al programador crearlo para que todo quede documentado. No hace falta para correcciones triviales (textos, formato, tests de código existente, documentación).
---

# Ticket antes de la feature

En este proyecto todo trabajo que cambia el comportamiento del sistema se planifica como ticket en Plane (proyecto **DDEV**) antes de programarlo. Esta skill evita que una feature nazca solo en el chat y quede sin documentar.

## 1. Decidir si hace falta ticket

**Hace falta** cuando el pedido:
- agrega o cambia una función, pantalla, flujo, regla de negocio, permiso o integración;
- cambia la base de datos (modelos, migraciones);
- corrige un error que toca lógica de más de una o dos líneas (ticket de tipo error).

**No hace falta** para: errores de tipeo o textos, formato o lint, tests nuevos de código que ya existe, documentación, subir una dependencia, revertir un cambio propio, o seguir un ticket que ya está en curso.

Si dudás, tratalo como feature.

## 2. Buscar el ticket

1. Si la persona nombró un ticket (`DDEV-123`), leelo con el conector de Plane (`workitem`, acción `retrieve_by_identifier`).
2. Si no, buscá en el proyecto DDEV por palabras clave del pedido (`workitem`, acción `search`), incluidos los tickets cerrados y los de Backlog. Puede que la idea ya esté registrada.
3. Mostrá en pocas líneas lo que encontraste y confirmá que el alcance del ticket coincide con lo que se pide.

## 3. Si hay ticket

- Leé la descripción y los criterios de aceptación y trabajá contra ellos.
- Usá el número en el nombre de la rama (`feat/ddev-123-…`), en los mensajes de commit y en el título del pull request.

## 4. Si no hay ticket: frená antes de escribir código

Decilo en una línea: "Esto no está planificado en Plane." Después proponé un borrador y preguntá si lo creás:

- **Título:** corto y específico.
- **Contexto:** para qué se pide y quién lo pidió, con las palabras de la persona.
- **Alcance:** qué entra y qué no.
- **Criterios de aceptación:** verificables.
- **Prioridad y módulo** sugeridos.

Creá el ticket solo después del OK (`workitem`, acción `create`, proyecto DDEV, estado Backlog o Todo). Antes de crearlo, revisá que no haya un duplicado.

Si la persona prefiere seguir sin ticket, respetalo: seguí, dejá dicho en el resumen final que el trabajo quedó sin ticket y ofrecé crearlo al terminar, para que la documentación no se pierda.

## 5. Al terminar

- Comentá en el ticket qué se hizo, qué tests se corrieron y qué no se probó (`workitem_comment`).
- Pasalo a Done solo cuando esté mergeado y la persona lo confirme.

## Reglas que no se saltean

- **Nada sensible en Plane.** Ni claves, ni tokens, ni contraseñas, ni datos personales de clientes en un ticket o comentario.
- **No mezclar trabajo.** Si en el árbol de trabajo hay cambios sin commitear que no son de este pedido, avisá y no los toques ni los incluyas.
- **Una limitación:** esta skill solo actúa cuando Claude la usa. El control que no se puede saltear es el chequeo del CI que exige el número de ticket en la rama o en el pull request (pendiente, ver el ticket de guardas de calidad en Plane).
