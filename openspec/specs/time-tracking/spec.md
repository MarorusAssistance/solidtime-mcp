# time-tracking Specification

## Purpose
Permite que uno o varios agentes registren en Solidtime, por su cuenta y a la vez, el tiempo de la tarea en la que trabajan, usando nombres y hora local y sin exponer al cliente final la identidad del agente.
## Requirements
### Requirement: Abrir un bloque de trabajo
El servidor SHALL abrir para el agente indicado un bloque: una entrada de Solidtime con inicio y fin iguales al momento de inicio, la descripción dada, el proyecto y la tarea resueltos por nombre si se indican, `billable` igual al del proyecto y las etiquetas del agente y de bloque abierto. El inicio por defecto SHALL ser el momento actual.

#### Scenario: Agente sin bloque abierto
- **WHEN** el agente `claude-code/repo` no tiene bloque abierto y pide empezar con un proyecto
- **THEN** se crea una entrada de duración cero para el miembro del usuario con el proyecto resuelto, `billable` del proyecto y las etiquetas `agent:claude-code/repo` y `mcp:open`

#### Scenario: Misma tarea ya abierta
- **WHEN** el agente ya tiene un bloque abierto con la misma descripción, proyecto y tarea
- **THEN** no se crea ninguna entrada, el fin del bloque pasa al momento actual y la respuesta indica `extended: true`

#### Scenario: Cambio de tarea
- **WHEN** el agente tiene un bloque abierto con otra tarea
- **THEN** ese bloque se cierra con fin igual al nuevo inicio, se abre el nuevo y la respuesta incluye el bloque cerrado con sus minutos

#### Scenario: Agentes en paralelo
- **WHEN** dos agentes distintos abren bloques a la vez
- **THEN** ambos bloques quedan abiertos sin que uno cierre el otro

#### Scenario: Inicio en el futuro
- **WHEN** se indica un inicio posterior al momento actual
- **THEN** la herramienta devuelve un error que explica que el inicio no puede estar en el futuro

### Requirement: Cerrar un bloque de trabajo
El servidor SHALL cerrar el bloque abierto del agente indicado, fijando su fin en el momento actual o en la hora dada y quitando la etiqueta de bloque abierto.

#### Scenario: Con bloque abierto
- **WHEN** el agente tiene un bloque abierto y pide cerrarlo
- **THEN** la respuesta devuelve `stopped: true` con el bloque y sus minutos

#### Scenario: Sin bloque abierto
- **WHEN** el agente no tiene ningún bloque abierto
- **THEN** la respuesta devuelve `stopped: false` y no es un error

#### Scenario: Fin anterior al inicio
- **WHEN** la hora de fin indicada es anterior al inicio del bloque
- **THEN** la herramienta devuelve un error que lo explica y no modifica la entrada

### Requirement: Consultar lo que está en marcha
El servidor SHALL devolver los bloques abiertos (todos o los de un agente) con agente, descripción, nombres de proyecto, tarea y cliente, inicio local y minutos; el temporizador de Solidtime si el usuario tiene uno en marcha; y siempre la fecha y hora actuales y la zona horaria del usuario.

#### Scenario: Nada en marcha
- **WHEN** no hay bloques abiertos ni temporizador
- **THEN** la respuesta trae listas vacías, `now` y `timezone`, sin error

#### Scenario: Varios agentes
- **WHEN** hay bloques abiertos de dos agentes
- **THEN** la respuesta lista ambos con el nombre de su agente

### Requirement: Bloques abandonados
El servidor SHALL NOT alargar un bloque que lleve más de 2 horas sin actualizarse. Al reanudar la misma tarea SHALL abrir un bloque nuevo, y al cerrarlo sin hora explícita SHALL dejar el fin en su última actualización y avisar para que el usuario lo revise.

#### Scenario: Reanudar tras una noche
- **WHEN** el bloque abierto del agente se actualizó por última vez hace 20 horas y el agente vuelve a empezar la misma tarea
- **THEN** el bloque anterior se cierra en su última actualización y se abre uno nuevo

#### Scenario: Cerrar un bloque olvidado
- **WHEN** se cierra sin hora un bloque actualizado por última vez hace 14 horas
- **THEN** su fin queda en esa última actualización y la respuesta incluye una nota para preguntar al usuario

### Requirement: Identidad del agente fuera de lo visible para el cliente
El servidor SHALL guardar la identidad del agente solo en etiquetas y SHALL NOT incluirla en la descripción de la entrada.

#### Scenario: Descripción limpia
- **WHEN** un agente abre un bloque con la descripción "Maquetar portada"
- **THEN** la descripción guardada en Solidtime es exactamente "Maquetar portada"

### Requirement: Horas en la zona del usuario
El servidor SHALL interpretar las horas sin zona en la zona horaria del perfil del usuario en Solidtime y SHALL enviarlas a la API en UTC con el formato `Y-m-d\TH:i:s\Z`.

#### Scenario: Hora local en invierno
- **WHEN** el usuario está en Europe/Madrid y se indica `2026-11-28T16:30`
- **THEN** la API recibe `2026-11-28T15:30:00Z`

