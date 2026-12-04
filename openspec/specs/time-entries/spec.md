# time-entries Specification

## Purpose
Permite registrar tiempo ya trabajado y revisar, corregir o borrar entradas concretas del usuario, con nombres y hora local.
## Requirements
### Requirement: Registrar tiempo pasado
El servidor SHALL crear una entrada cerrada con descripción, inicio y fin o duración, proyecto y tarea resueltos por nombre y `billable` del proyecto. SHALL avisar de las entradas que se solapen sin impedir el registro.

#### Scenario: Con duración
- **WHEN** se registra un bloque con inicio `2026-12-01T16:00` y 120 minutos
- **THEN** se crea una entrada de 16:00 a 18:00 hora local

#### Scenario: Solape
- **WHEN** ya existe una entrada de 16:30 a 17:00 y se registra otra de 16:00 a 18:00
- **THEN** se crea la entrada y la respuesta incluye la existente en `overlapping_entries`

#### Scenario: Fin y duración a la vez
- **WHEN** se indican fin y duración
- **THEN** la herramienta devuelve un error que pide solo uno de los dos

#### Scenario: Fin en el futuro
- **WHEN** el fin indicado es posterior al momento actual
- **THEN** la herramienta devuelve un error que remite a `start_timer`

### Requirement: Listar entradas
El servidor SHALL devolver las entradas del usuario que empiezan en el rango indicado, más recientes primero, con un máximo de 50, el total y si se han recortado.

#### Scenario: Más entradas que el límite
- **WHEN** hay 30 entradas en el rango y el límite es 20
- **THEN** se devuelven 20, con `total: 30` y `truncated: true`

### Requirement: Corregir una entrada
El servidor SHALL cambiar solo los campos indicados de la entrada. Al cambiar de proyecto o tarea SHALL recalcular `billable`.

#### Scenario: Mover a una tarea
- **WHEN** se mueve una entrada a la tarea "T-41"
- **THEN** la entrada queda con esa tarea, su proyecto y el `billable` del proyecto

#### Scenario: Entrada inexistente
- **WHEN** se corrige un `entry_id` que no existe
- **THEN** la herramienta devuelve un error que sugiere `list_time_entries`

### Requirement: Borrar una entrada
El servidor SHALL borrar la entrada indicada y SHALL devolver `deleted: false`, sin error, si ya no existe.

#### Scenario: Borrar dos veces
- **WHEN** se borra la misma entrada dos veces
- **THEN** la primera respuesta es `deleted: true` y la segunda `deleted: false`

