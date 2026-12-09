# prompts Specification

## Purpose
Ofrece peticiones predefinidas para los casos frecuentes, que los clientes muestran como comandos, con los pasos exactos que debe seguir el modelo.
## Requirements
### Requirement: Resumen semanal
El servidor SHALL ofrecer el prompt `weekly_summary`, con semana opcional, que pide los totales por proyecto y por día con `summarize_time` y lo que sigue abierto con `get_active_timer`.

#### Scenario: Semana en curso
- **WHEN** se usa sin argumentos
- **THEN** el mensaje pide el resumen de la semana actual nombrando `summarize_time` y `get_active_timer`

#### Scenario: Otra semana
- **WHEN** se indica `2026-11-18`
- **THEN** el mensaje pide la semana de lunes a domingo que contiene ese día, con las fechas exactas

### Requirement: Datos para factura
El servidor SHALL ofrecer el prompt `client_invoice` con cliente, mes y tarifa opcional, que pide las líneas por descripción con `summarize_time` para el mes completo y no modifica datos.

#### Scenario: Mes válido
- **WHEN** se pide ACME en `2026-02`
- **THEN** el mensaje usa desde `2026-02-01` hasta `2026-02-28T23:59` y agrupa por descripción

#### Scenario: Mes mal escrito
- **WHEN** el mes no tiene formato `YYYY-MM`
- **THEN** el mensaje pide al modelo que pregunte por el mes con ese formato, en lugar de fallar

### Requirement: Revisión de un día
El servidor SHALL ofrecer el prompt `review_day`, con día opcional, que pide listar las entradas del día, señalar solapes, huecos y entradas incompletas, y aplicar correcciones solo tras confirmación.

#### Scenario: Revisión
- **WHEN** se usa con `2026-11-20`
- **THEN** el mensaje nombra `list_time_entries` para ese día y exige confirmar antes de `update_time_entry` o `delete_time_entry`

