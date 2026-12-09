## MODIFIED Requirements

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
