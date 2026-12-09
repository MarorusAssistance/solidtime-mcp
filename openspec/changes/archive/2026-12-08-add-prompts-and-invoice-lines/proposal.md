## Why

Las herramientas cubren todas las intenciones, pero quien usa el servidor tiene que saber cómo pedir cada cosa, y un modelo pequeño puede no encadenar bien las llamadas para un informe o una factura. Además, para facturar hacen falta líneas por concepto y `summarize_time` solo agrupa por proyecto, tarea, cliente, día o agente.

## What Changes

- Tres prompts MCP, que los clientes muestran como comandos para elegir:
  - `weekly_summary`: horas de la semana por proyecto y por día, y qué sigue abierto.
  - `client_invoice`: líneas de factura de un cliente en un mes, por concepto, con importes.
  - `review_day`: revisión de las entradas de un día (solapes, huecos, entradas sin proyecto) proponiendo correcciones que se aplican solo tras confirmar.
- `summarize_time` admite `group_by="description"`, que agrupa por descripción: las líneas de una factura.

Intenciones que cubren: "¿cómo llevo la semana?", "prepárame la factura de ACME de noviembre", "repasa lo de ayer, que creo que hay algo mal" y "¿en qué conceptos se fueron las horas?".

## Capabilities

### New Capabilities

- `prompts`: peticiones predefinidas para los casos frecuentes.

### Modified Capabilities

- `time-summary`: agrupación por descripción.

## No objetivos

- Generar el documento de la factura: el prompt prepara los datos.
- Prompts para registrar tiempo: el agente ya lo hace solo con las `instructions`.

## Impact

- `src/solidtime_mcp/server.py`: prompts registrados en `create_server`.
- `src/solidtime_mcp/entries.py`: nueva agrupación.
- `tests/`: prompts y agrupación; el Solidtime falso agrupa por descripción.
- `README.md`, `README.en.md` y `docs/diseno.md`.
