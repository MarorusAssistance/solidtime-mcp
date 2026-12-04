# catalog Specification

## Purpose
Permite al agente encontrar proyectos, tareas y clientes por nombre aproximado o ID de tarea, listar lo pendiente y crear proyectos o tareas que falten sin duplicarlos.
## Requirements
### Requirement: Buscar proyectos, tareas y clientes
El servidor SHALL devolver hasta 15 elementos que encajen con la consulta, con su tipo, nombre, proyecto, cliente, si es facturable y si está terminado, junto con el total de coincidencias.

#### Scenario: Tareas pendientes
- **WHEN** se busca sin consulta y con tipo tarea
- **THEN** se devuelven solo las tareas no terminadas de proyectos activos

#### Scenario: ID de tarea
- **WHEN** se busca "t42" y existe "[T-42] Maquetar portada"
- **THEN** se devuelve esa tarea con el nombre de su proyecto

#### Scenario: Sin coincidencias exactas
- **WHEN** se busca un nombre con una errata
- **THEN** se devuelven los elementos de nombre más parecido

### Requirement: Crear proyecto o tarea sin duplicar
El servidor SHALL crear el proyecto o la tarea indicados y SHALL devolver el existente con `created: false` si ya hay uno con el mismo nombre normalizado (en el mismo proyecto, si es tarea).

#### Scenario: Tarea nueva
- **WHEN** se pide crear la tarea "Revisar textos" en el proyecto "Web"
- **THEN** se crea dentro de ese proyecto y la respuesta indica `created: true`

#### Scenario: Ya existe
- **WHEN** se pide crear un proyecto que ya existe con otras mayúsculas
- **THEN** no se crea nada y se devuelve el existente con `created: false`

#### Scenario: Tarea sin proyecto
- **WHEN** se pide crear una tarea sin indicar proyecto
- **THEN** la herramienta devuelve un error que pide el proyecto

