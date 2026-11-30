## 1. Cliente de Solidtime

- [x] 1.1 Resolver y cachear organización, `member_id` y zona horaria del usuario
- [x] 1.2 Listados paginados de proyectos, tareas, clientes y etiquetas con caché de 5 minutos y recarga forzada
- [x] 1.3 Crear etiquetas; listar, crear y actualizar entradas; traducir errores de la API a mensajes accionables

## 2. Resolución de nombres y horas

- [x] 2.1 Módulo de resolución: normalización, ID de AFFiNE, niveles, candidatos
- [x] 2.2 Módulo de horas: hora local a UTC y UTC a local con la zona del usuario
- [x] 2.3 Tests unitarios de ambos módulos

## 3. Bloques y herramientas

- [x] 3.1 Lógica de bloques: abrir, alargar, cambiar y cerrar por agente
- [x] 3.2 `get_active_timer` ampliada y sus tests
- [x] 3.3 `start_timer` y sus tests (nuevo, alargar, cambiar, paralelo, futuro, ambigüedad)
- [x] 3.4 `stop_timer` y sus tests (con bloque, sin bloque, fin anterior)
- [x] 3.5 Anotaciones e `instructions` del servidor

## 4. Verificación y documentación

- [x] 4.1 `uv run pytest -q` en verde y `openspec validate --strict` sin errores
- [x] 4.2 Prueba real contra Solidtime local con dos agentes en paralelo; borrar después las entradas de prueba
- [x] 4.3 Actualizar el estado de las herramientas en `README.md` y en el documento de diseño
