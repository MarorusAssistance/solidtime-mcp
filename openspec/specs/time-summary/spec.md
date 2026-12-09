# time-summary Specification

## Purpose
Da al agente totales de tiempo ya agregados por el servidor, con importes, para responder preguntas de seguimiento y de facturación sin cargar entradas sueltas en el contexto.
## Requirements
### Requirement: Resumen agregado
El servidor SHALL devolver el total de minutos y horas del rango y hasta 30 grupos ordenados de mayor a menor (por fecha si se agrupa por día), sumando el resto en "Other". Los grupos SHALL poder ser proyecto, tarea, cliente, día, agente o descripción.

#### Scenario: Por proyecto
- **WHEN** se resume octubre agrupando por proyecto
- **THEN** cada grupo trae el nombre del proyecto y sus horas, de mayor a menor

#### Scenario: Semana en curso por defecto
- **WHEN** se pide un resumen sin fechas ni filtros
- **THEN** el rango empieza el lunes de la semana actual a las 00:00 hora local

#### Scenario: Por descripción
- **WHEN** se resume agrupando por descripción
- **THEN** cada grupo es una descripción con sus horas, y las entradas sin descripción van en "(no description)"

### Requirement: Importes
El servidor SHALL calcular importes con la tarifa indicada si se pasa; si no, SHALL usar el coste de Solidtime cuando exista; y SHALL indicar el origen en `rate_source`.

#### Scenario: Tarifa indicada
- **WHEN** hay 10 horas y se pasa `hourly_rate` 40
- **THEN** `amount_total` es 400 y `rate_source` es `parameter`

### Requirement: Tiempo por agente
El servidor SHALL permitir agrupar y filtrar por agente usando las etiquetas de agente, sin contar etiquetas internas como grupos.

#### Scenario: Dos agentes
- **WHEN** dos agentes tienen tiempo registrado y se agrupa por agente
- **THEN** aparece un grupo por agente y ninguno para la etiqueta de bloque abierto

