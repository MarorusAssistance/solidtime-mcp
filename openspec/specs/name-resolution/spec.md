# name-resolution Specification

## Purpose
Convierte los nombres aproximados de proyectos y tareas que usa el agente en los elementos concretos de Solidtime, sin exponer UUID y avisando cuando hay ambigüedad.
## Requirements
### Requirement: Búsqueda tolerante por nombre
El servidor SHALL encontrar proyectos y tareas sin distinguir mayúsculas ni tildes y por fragmento del nombre, priorizando la coincidencia exacta sobre la que empieza por y esta sobre la que contiene.

#### Scenario: Fragmento sin tilde
- **WHEN** existe el proyecto "Escala Luna" y se busca "escala"
- **THEN** se resuelve a "Escala Luna" si es el único que encaja

### Requirement: Búsqueda por ID de AFFiNE
El servidor SHALL reconocer los IDs de tarea de AFFiNE en las formas `t42`, `T-42` y `[T-42]` y encontrar la tarea cuyo nombre empieza por `[T-42]`.

#### Scenario: ID sin guion
- **WHEN** existe la tarea "[T-42] Maquetar portada" y se busca "t42"
- **THEN** se resuelve a esa tarea

### Requirement: Ambigüedad y ausencia
El servidor SHALL devolver un error con hasta 5 candidatos cuando un nombre encaja con varios elementos o con ninguno, para que el agente pueda preguntar al usuario.

#### Scenario: Varios candidatos
- **WHEN** existen "Escala Luna" y "Escala Sol" y se busca "escala"
- **THEN** la herramienta devuelve un error que nombra ambos candidatos

#### Scenario: Ningún candidato
- **WHEN** se busca un nombre que no encaja con nada
- **THEN** la herramienta devuelve un error con los nombres más parecidos

### Requirement: Tarea dentro de su proyecto
Cuando se indican proyecto y tarea, el servidor SHALL buscar la tarea solo dentro de ese proyecto. Cuando solo se indica la tarea, SHALL deducir el proyecto de ella.

#### Scenario: Solo tarea
- **WHEN** se indica la tarea "[T-42] Maquetar portada" sin proyecto
- **THEN** la entrada se asocia al proyecto de esa tarea

