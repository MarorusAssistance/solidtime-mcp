# Notas sobre la API de Solidtime

## Fuentes de la spec

- **`docs/solidtime-api.json`**: spec OpenAPI 3.1 completa exportada de la instancia local
  (28/11/2026). 54 rutas, 81 operaciones. Es la referencia buena.
- `docs/solidtime-openapi.json`: el `openapi.json` de la raíz del repo oficial. Está desactualizado
  (9 endpoints, `/organization/{id}` en singular). Solo como referencia histórica.
- `routes/api.php` del repo `solidtime-io/solidtime` sigue siendo la fuente de verdad del código.

### Cómo regenerar la spec

`http://localhost:8000/docs/api.json` devuelve **403**: Scramble solo publica la documentación
cuando la app corre en entorno `local`, y la imagen de Docker corre en `production`. En su lugar
se exporta desde el contenedor:

```bash
cd ../solidtime-selfhost/1-docker-with-database
docker compose exec -T scheduler php artisan scramble:export --path=/tmp/solidtime-api.json
docker compose cp scheduler:/tmp/solidtime-api.json ../../solidtime-mcp/docs/solidtime-api.json
```

## Lo básico

- Prefijo: `<base_url>/api/v1`. En la spec las rutas empiezan por `/v1/...` y el servidor es `<base_url>/api`.
- Auth: `Authorization: Bearer <token personal>` y `Accept: application/json`.
- Respuestas envueltas en `{"data": ...}` (Laravel API Resources). Los listados de proyectos,
  clientes, tareas y miembros van **paginados** (`page`, con `links` y `meta`).
- `GET /users/me/time-entries/active` devuelve **404 cuando no hay temporizador**: no es un error.
  No depende de la organización.

## Lo que cuenta la propia spec (sección "Getting started")

La descripción de la spec trae una guía pensada para clientes de la API. Lo relevante para el MCP:

- **member_id, no user_id.** `GET /users/me/memberships` da el ID de organización y el ID de
  miembro (el `id` de la membership). Casi todo filtra por miembro.
- **Owners y admins ven toda la organización.** `GET /time-entries` y `/time-entries/aggregate`
  devuelven las entradas de todos los miembros si no se pasa `member_id`. Para "mis horas" hay que
  pasarlo siempre.
- **Nombres a IDs con los listados.** No hay parámetro de búsqueda por nombre en
  `GET /projects`, `/clients`, `/tasks` ni `/tags`: hay que traer el listado y buscar en el servidor.
  `GET /tasks` filtra por `project_id` y `done` (`true`, `false`, `all`).
  Proyectos y clientes filtran por `archived` (`true`, `false`, `all`).
- **UTC con formato estricto**: `Y-m-d\TH:i:s\Z`, por ejemplo `2026-10-02T07:30:00Z`. Sin
  milisegundos ni offset. Las horas y los límites de día locales se convierten a UTC antes de enviarlos.
- **Dinero en céntimos**: `8000` son 80,00 en la moneda de la organización.
- **Un solo temporizador por miembro.** Para arrancar uno nuevo hay que parar antes el activo.
- **`billable` no se hereda del proyecto.** Al crear una entrada es obligatorio y hay que copiarlo
  del `is_billable` del proyecto.

## Endpoints que probablemente usarás

| Intención | Endpoint |
|---|---|
| Quién soy | `GET /users/me` |
| Organizaciones y member_id | `GET /users/me/memberships` |
| Temporizador activo | `GET /users/me/time-entries/active` |
| Crear o arrancar entrada | `POST /organizations/{org}/time-entries` (sin `end` queda activa) |
| Editar o parar entrada | `PUT /organizations/{org}/time-entries/{id}` |
| Mover varias entradas | `PATCH /organizations/{org}/time-entries` con `ids` y `changes` |
| Listar entradas | `GET /organizations/{org}/time-entries` |
| Resumen agregado | `GET /organizations/{org}/time-entries/aggregate` |
| Proyectos, clientes, tareas, etiquetas | `GET /organizations/{org}/{projects,clients,tasks,tags}` |

### Detalles de los endpoints de time entries

- **`POST /time-entries`**: obligatorios `member_id`, `start` y `billable`. Opcionales `end`,
  `project_id`, `task_id`, `description`, `tags` (IDs) y `type`.
- **`PUT /time-entries/{id}`**: todos los campos opcionales; para parar basta con `end`.
- **No existe `GET /time-entries/{id}`**: para leer una entrada concreta se usa el listado con filtros.
- **Filtros de `GET /time-entries`**: `member_id`, `project_ids[]`, `client_ids[]`, `task_ids[]`,
  `tag_ids[]`, `start`, `end`, `active`, `billable`, `type`, `limit`, `offset`.
- **`GET /time-entries/aggregate`**: `group` y `sub_group` admiten `day`, `week`, `month`, `year`,
  `user`, `project`, `task`, `client`, `billable`, `description`, `tag` y `type`. Mismos filtros que
  el listado más `fill_gaps_in_time_groups`. Duraciones en `seconds` y coste en `cost` (céntimos).
- **`type`** de una entrada: `work` o `break`.
- **Redondeo**: `rounding_type` (`up`, `down`, `nearest`) y `rounding_minutes`, en el listado y en el agregado.

## Otras áreas que existen (probablemente fuera del MCP)

Charts del dashboard (`/charts/*`), objetivos (`/goals`), informes compartibles (`/reports`),
importación y exportación, invitaciones, miembros de proyecto y gestión de tokens de API
(`/users/me/api-tokens`).
