# Notas sobre la API de Solidtime

- **El `openapi.json` de la raíz del repo oficial está desactualizado**: solo tiene 9 endpoints
  y usa `/organization/{id}` (singular). Las rutas reales usan `/organizations/{id}` (plural).
  Lo guardo en `solidtime-openapi.json` solo como referencia histórica.
- **Fuente fiable 1**: `routes/api.php` del repo `solidtime-io/solidtime`.
- **Fuente fiable 2**: tu propia instancia genera la spec completa con Scramble:
  `http://localhost:8000/docs/api.json`  ← descárgala aquí cuando Solidtime esté arrancado:
  `curl -s http://localhost:8000/docs/api.json -o docs/solidtime-api.json`
  (si no responde en esa ruta, prueba `/docs/api` en el navegador).
- Prefijo: `<base_url>/api/v1`. Auth: `Authorization: Bearer <token personal>`.
- Respuestas envueltas en `{"data": ...}` (Laravel API Resources).
- `GET /users/me/time-entries/active` devuelve **404 cuando no hay temporizador**: no es un error.

## Endpoints que probablemente usarás

| Intención | Endpoint |
|---|---|
| Quién soy | `GET /users/me` |
| Mis organizaciones | `GET /users/me/memberships` |
| Temporizador activo | `GET /users/me/time-entries/active` |
| Crear/arrancar entrada | `POST /organizations/{org}/time-entries` |
| Editar/parar entrada | `PUT /organizations/{org}/time-entries/{id}` |
| Listar entradas | `GET /organizations/{org}/time-entries` |
| Resumen agregado | `GET /organizations/{org}/time-entries/aggregate` |
| Proyectos / clientes / tareas / etiquetas | `GET /organizations/{org}/{projects,clients,tasks,tags}` |
