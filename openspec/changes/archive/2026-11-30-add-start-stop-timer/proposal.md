## Why

Hasta ahora el MCP solo consulta el temporizador. El objetivo es que cada agente (Claude Code o los agentes del orquestador) registre solo el tiempo de la tarea en la que trabaja, avise al empezar o al cambiar de tarea, y que varios agentes puedan hacerlo a la vez. Solidtime solo admite un temporizador en marcha por usuario, así que el registro no puede basarse en su temporizador.

## What Changes

- **Registro por bloques**: un bloque es una entrada de Solidtime ya cerrada que empieza con duración cero y cuyo fin se va alargando. Lleva la etiqueta del agente (`agent:<nombre>`) y una etiqueta interna de bloque abierto. Varios agentes pueden tener bloques abiertos a la vez.
- Nueva herramienta `start_timer`: abre un bloque para un agente con descripción y, opcionalmente, proyecto y tarea por nombre. Si el agente ya tiene un bloque abierto para la misma tarea, lo alarga hasta ahora; si es para otra, cierra el anterior y abre el nuevo.
- Nueva herramienta `stop_timer`: cierra el bloque abierto de un agente. Sin bloque abierto devuelve `stopped: false`, no un error.
- `get_active_timer` se amplía: devuelve los bloques abiertos (con agente, nombres de proyecto, tarea y cliente y minutos), el temporizador de Solidtime si el usuario tiene uno en marcha desde la web, y la fecha, la hora y la zona horaria actuales. **BREAKING**: cambia la forma de la respuesta.
- Resolución de nombres en el servidor: sin mayúsculas ni tildes, por fragmento y por ID de AFFiNE (`t42`, `T-42`, `[T-42]`); ambigüedad o ausencia devuelven error con candidatos.
- Horas en la zona del perfil del usuario; el servidor convierte a UTC.
- El servidor resuelve organización, `member_id`, zona horaria y etiquetas; `billable` se copia del proyecto.
- Las `instructions` del servidor explican al agente cuándo registrar por su cuenta.

Intenciones que cubren: que el agente registre su trabajo sin que se lo pidan, "para", "lo dejo por hoy" y "¿qué está en marcha?".

## Capabilities

### New Capabilities

- `time-tracking`: abrir, alargar, cerrar y consultar bloques de trabajo por agente.
- `name-resolution`: convertir nombres aproximados de proyectos y tareas en los elementos de Solidtime.

### Modified Capabilities

Ninguna (no hay specs previas).

## No objetivos

- Fork de Solidtime o un miembro por agente.
- Usar el temporizador de Solidtime desde el MCP: solo se consulta.
- `log_time`, listados, edición, borrado y resúmenes: changes posteriores.
- La herramienta `find_projects_and_tasks` y los resources: change posterior.
- Preguntar con elicitation antes de cambiar de bloque.
- Crear proyectos, tareas o clientes.

## Impact

- `src/solidtime_mcp/client.py`: contexto de usuario, listados paginados con caché, etiquetas y entradas.
- Nuevos módulos para resolución de nombres, conversión de horas y lógica de bloques.
- `src/solidtime_mcp/server.py`: dos herramientas nuevas, `get_active_timer` ampliada e `instructions`.
- `tests/`: tests nuevos y ajuste de los existentes.
- `README.md`: estado de las herramientas.
