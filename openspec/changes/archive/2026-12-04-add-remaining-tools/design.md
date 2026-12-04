## Context

El change anterior dejó resueltos el contexto del usuario, la resolución de nombres, la hora local y la vista de entradas con nombres. Las herramientas nuevas se apoyan en esas piezas. La API filtra entradas por inicio (`start` y `end` comparan la hora de inicio), limita el listado a 500 y devuelve `meta.total`. El agregado devuelve `seconds` y `cost` (céntimos) totales y por grupo, con claves que son IDs.

## Goals / Non-Goals

**Goals:**
- Completar el catálogo de diez herramientas sin exponer UUID salvo el `entry_id` de las entradas.
- Respuestas acotadas: nunca más de 50 entradas ni 30 grupos en el contexto del modelo.

**Non-Goals:**
- Operaciones masivas, facturación o configuración.

## Decisions

- **Módulos por dominio**: `catalog.py` (buscar y crear) y `entries.py` (registrar, listar, corregir, borrar y resumir), ambos sobre `Tracker` para resolver nombres, gestionar etiquetas y describir entradas.
- **Búsqueda**: los mismos niveles que la resolución (exacto, empieza por, contiene, ID de AFFiNE), aplicados por tipo. Si no hay coincidencias se devuelven parecidos con `difflib`. Sin consulta, lista lo activo: proyectos no archivados y tareas no terminadas. Máximo 15 resultados con el total.
- **Crear sin duplicar**: antes de crear se recarga el catálogo y se busca el mismo nombre normalizado (dentro del proyecto si es tarea). El color del proyecto, obligatorio en la API, se elige de forma estable a partir del nombre. Un proyecto con cliente es facturable por defecto.
- **`log_time`**: exige fin o duración, no ambos. Rechaza fin en el futuro y remite a `start_timer` para trabajo en curso. Antes de crear busca entradas que se solapen (pide desde un día antes del inicio, porque la API filtra por inicio) y las devuelve como aviso sin bloquear. Con `agent` añade su etiqueta, sin la de bloque abierto.
- **`update_time_entry`**: solo envía lo indicado. Cambiar de proyecto o tarea recalcula `billable` y, si solo cambia el proyecto, quita la tarea. Un 404 se traduce a "no existe, usa `list_time_entries`".
- **`delete_time_entry`**: 404 devuelve `deleted: false`, así repetir la llamada es seguro. Anotada como destructiva para que el cliente pida confirmación.
- **`summarize_time`**: sin fechas y sin filtros, la semana en curso; sin fechas y con filtros, desde siempre. Agrupar por agente usa el agregado por etiqueta y descarta etiquetas que no son de agente. Importes: con `hourly_rate`, horas por tarifa; si no, el coste de Solidtime cuando lo hay; si no, sin importe. `rate_source` dice de dónde sale.
- **Resource de proyectos**: estático (`solidtime://projects`) y en Markdown. El SDK no inyecta `Context` en resources estáticos, así que lee el cliente compartido que guarda el `lifespan`.

## Risks / Trade-offs

- El total por agente puede no coincidir con la suma de grupos si una entrada tiene varias etiquetas de agente. No ocurre con entradas creadas por el servidor.
- El aviso de solapes no detecta entradas que empezaron más de un día antes del bloque. Aceptable para jornadas normales.
