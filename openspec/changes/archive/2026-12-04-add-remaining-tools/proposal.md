## Why

El servidor solo registra tiempo en vivo. Para cubrir el resto de intenciones del catálogo (buscar proyectos y tareas, apuntar tiempo pasado, revisar y corregir entradas, y obtener totales e importes) faltan siete herramientas. Con ellas el catálogo queda completo en diez.

## What Changes

- `find_projects_and_tasks`: búsqueda tolerante de proyectos, tareas y clientes; sin consulta lista lo pendiente.
- `create_project_or_task`: crea un proyecto o una tarea si no existe; idempotente por nombre.
- `log_time`: registra un bloque pasado con fin o duración, avisa de solapes y admite etiqueta de agente.
- `list_time_entries`: entradas de un rango, con filtros y límite.
- `update_time_entry`: corrige descripción, proyecto, tarea o horas de una entrada.
- `delete_time_entry`: borra una entrada; idempotente.
- `summarize_time`: totales agregados por proyecto, tarea, cliente, día o agente, con importes opcionales.
- Resource `solidtime://projects`: proyectos activos con su cliente y sus tareas pendientes, para adjuntar como contexto.
- `instructions` del servidor actualizadas con el uso de las nuevas herramientas.

Intenciones que cubren: "¿qué tareas tenemos pendientes?", "no existe, créalo", "apunta 2 h ayer", "¿qué he apuntado hoy?", "ese acabó a las 7", "borra el duplicado", "¿cuántas horas para ACME en octubre?", "¿cuánto facturo a 40 €/h?" y "¿cuánto ha trabajado cada agente?".

## Capabilities

### New Capabilities

- `catalog`: buscar y crear proyectos y tareas por nombre.
- `time-entries`: registrar tiempo pasado y revisar, corregir y borrar entradas.
- `time-summary`: totales e importes agregados.

### Modified Capabilities

Ninguna.

## No objetivos

- Crear o editar clientes, tarifas, miembros u organización.
- Generar facturas: `summarize_time` aporta los datos.
- Editar varias entradas en una sola llamada.
- Autenticación del transporte HTTP.

## Impact

- `src/solidtime_mcp/client.py`: creación en el catálogo, borrado, listado con total y agregados.
- Nuevos módulos `catalog.py` y `entries.py`; `tracking.py` expone resolución y etiquetas.
- `src/solidtime_mcp/server.py`: siete herramientas, un resource e `instructions`.
- `tests/`: el Solidtime falso gana borrado y agregados; tests nuevos.
- `README.md`, `README.en.md` y `docs/diseno.md`: estado de las herramientas.
