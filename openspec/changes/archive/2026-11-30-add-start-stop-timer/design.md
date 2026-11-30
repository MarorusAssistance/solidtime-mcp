## Context

Solidtime limita a un temporizador en marcha por usuario en todas sus organizaciones. Las entradas cerradas sí pueden solaparse (salvo que la organización active `prevent_overlapping_time_entries`, que viene desactivado) y admiten duración cero (`end` es `after_or_equal:start`). Crear una entrada exige `member_id`, `start` en UTC (`Y-m-d\TH:i:s\Z`) y `billable`. Los listados de proyectos, tareas, clientes y etiquetas van paginados (500 por página) y no buscan por nombre. No existe `GET` de una entrada suelta; el listado de entradas filtra por `member_id` y `tag_ids[]`.

## Goals / Non-Goals

**Goals:**
- Varios agentes registrando a la vez sin pisarse.
- Que el modelo no vea UUID, UTC, `member_id` ni `billable`.
- Que un agente caído nunca deje un registro inflado.
- Que el cliente final no vea nada del agente.

**Non-Goals:**
- Contador en vivo en la web de Solidtime.
- Herramientas de búsqueda, registro pasado o resumen.

## Decisions

- **Bloques en vez de temporizador**: abrir un bloque crea una entrada con `end = start` y las etiquetas `agent:<nombre>` y `mcp:open`. Alargar fija `end = ahora`. Cerrar fija `end` y quita `mcp:open`. Alternativas descartadas: fork de Solidtime (mantenimiento de imagen propia) y un miembro por agente (alta manual de miembros, y dos sesiones del mismo agente seguirían chocando).
- **Identidad del agente solo en etiquetas**: el nombre del agente nunca va en la descripción, que es lo que puede acabar en una factura o un informe para el cliente. Las etiquetas son internas de Solidtime.
- **Un bloque abierto por agente**: el bloque del agente se encuentra filtrando entradas del miembro por la etiqueta `mcp:open` y comprobando la del agente. Dos sesiones en paralelo deben usar nombres distintos (por ejemplo `claude-code/solidtime-mcp`); las `instructions` lo indican.
- **`start_timer` hace de latido**: llamarlo de nuevo con la misma descripción, proyecto y tarea alarga el bloque. Con otra tarea cierra el anterior en el instante del nuevo inicio. Así una sola herramienta cubre empezar, cambiar y seguir.
- **Bloques abandonados**: un bloque sin tocar más de 2 horas no se alarga sobre el hueco. Al reanudar se abre otro y al cerrarlo sin hora se deja en su última actualización, con una nota para el usuario. Así un agente caído o una noche de por medio nunca inflan horas.
- **Etiquetas gestionadas por el servidor**: busca `mcp:open` y `agent:<nombre>` y las crea si no existen.
- **Contexto de usuario en caché**: organización, `member_id` (el `id` de la membership) y zona horaria (`GET /users/me`) se resuelven una vez por proceso.
- **Catálogo en caché**: proyectos, tareas, clientes y etiquetas se leen paginando y se guardan 5 minutos; si una resolución falla, se recarga una vez antes de dar error.
- **Resolución por niveles**: normalizar (minúsculas, sin tildes, espacios compactados). Si la consulta parece un ID de AFFiNE se busca la tarea cuyo nombre empieza por `[T-n]`. Si no: nombre exacto, luego empieza por, luego contiene; se queda el primer nivel con resultados. Uno: resuelto. Varios: error con hasta 5. Ninguno: error con los 5 más parecidos (`difflib`). Con tarea sola, el proyecto sale de la tarea; con ambos, la tarea se busca dentro del proyecto.
- **Horas**: entradas `YYYY-MM-DDTHH:MM[:SS]` sin zona se interpretan en la zona del usuario; con offset se respeta. Salidas en hora local con offset.
- **Temporizador de la web**: `get_active_timer` lo sigue consultando (`/users/me/time-entries/active`, 404 = ninguno) para responder "¿qué está en marcha?" aunque el usuario lo haya arrancado a mano.
- **Errores**: excepción propia con mensaje en inglés que dice qué cambiar; los errores de validación de la API se traducen con su mensaje.
- **Anotaciones**: `get_active_timer` solo lectura; `start_timer` escritura no destructiva; `stop_timer` escritura no destructiva e idempotente.

## Risks / Trade-offs

- Sin contador en vivo en la web: el bloque solo crece cuando el agente llama a `start_timer` o `stop_timer`. Mitigación: las `instructions` piden alargar en cada cambio de paso relevante.
- Dos sesiones con el mismo nombre de agente se cierran el bloque la una a la otra. Mitigación: nombre por sesión en las `instructions`.
- Si la organización activa `prevent_overlapping_time_entries`, los bloques en paralelo fallarán. El error se devuelve explicado.
- Comparar "misma tarea" por descripción exacta puede no detectar variaciones mínimas; el coste es un bloque extra corto.
