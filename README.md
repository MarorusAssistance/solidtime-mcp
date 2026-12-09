# solidtime-mcp

[![CI](https://github.com/MarorusAssistance/solidtime-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/MarorusAssistance/solidtime-mcp/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.13-blue)
![MCP SDK](https://img.shields.io/badge/MCP%20SDK-2.x-purple)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

Servidor [MCP (Model Context Protocol)](https://modelcontextprotocol.io) para
[Solidtime](https://www.solidtime.io), el time tracker open source. Permite que agentes de IA
(Claude Code, Claude desde el móvil, un orquestador multiagente o un modelo local) consulten y
registren tiempo de trabajo por su cuenta, a la vez y sin pisarse.

[English version](README.en.md)

> Estado: catálogo completo (10 herramientas, 3 prompts y 1 resource), probado en CI y contra una instancia real
> de Solidtime, empaquetado en Docker y con OAuth 2.1 para usarlo desde internet. Próximo paso:
> evaluaciones con modelos locales (ver [Hoja de ruta](#hoja-de-ruta)).

## Qué resuelve

- Solidtime no tiene servidor MCP oficial.
- Su API tiene más de 80 operaciones con UUID, UTC estricto, `member_id` y campos obligatorios que
  un modelo no debería tener que conocer.
- Solidtime solo admite un temporizador en marcha por usuario, lo que rompe en cuanto varios agentes
  trabajan en paralelo.

## Aspectos técnicos destacados

- **Herramientas por intención, no por endpoint.** Catálogo de 10 herramientas o menos, pensado
  para que funcione también con modelos locales de contexto corto. Diseño completo y alternativas
  descartadas en [`docs/diseno.md`](docs/diseno.md).
- **Bloques de trabajo por agente.** En lugar del temporizador único, cada agente registra un bloque
  que crece mientras trabaja. Varios agentes registran a la vez, un agente caído nunca infla horas
  y su identidad va en etiquetas internas, nunca en la descripción que puede ver un cliente.
- **El modelo no ve la complejidad de la API.** Nombres aproximados en vez de UUID (incluidos IDs de
  tarea como `T-42`), hora local en vez de UTC, y organización, miembro y facturable resueltos por
  el servidor.
- **Errores que el modelo puede corregir.** Cada error explica qué cambiar y, si un nombre es
  ambiguo, trae los candidatos para que el agente pregunte en vez de adivinar.
- **Salida estructurada y anotaciones.** Cada herramienta publica su `outputSchema` y declara si es
  de solo lectura, idempotente o destructiva.
- **Acceso remoto seguro.** Para usarlo desde claude.ai el servidor es su propio servidor de
  autorización OAuth 2.1: registro dinámico de clientes limitado a URIs de retorno de confianza,
  PKCE, tokens rotatorios guardados solo como hash e inicio de sesión con contraseña scrypt. Se
  publica con Tailscale Funnel o Cloudflare Tunnel sin abrir puertos.
- **Tests sin red.** El servidor se prueba en memoria con el cliente MCP del SDK contra un Solidtime
  falso, en CI con Python 3.11, 3.12 y 3.13.
- **Desarrollo guiado por especificación.** Cada cambio se define antes como propuesta, diseño y
  spec con escenarios ([`openspec/`](openspec/)).

## Arquitectura

```mermaid
flowchart LR
    C["Clientes MCP<br/>Claude Code · claude.ai<br/>orquestador · modelo local"] -- "stdio / Streamable HTTP<br/>+ OAuth 2.1" --> T

    subgraph S["solidtime-mcp"]
        T["server.py<br/>herramientas, schemas<br/>e instrucciones"] --> K["tracking.py<br/>bloques por agente"]
        K --> R["resolve.py<br/>nombres e IDs de tarea"]
        K --> Z["timeutil.py<br/>hora local y UTC"]
        T --> O["auth.py<br/>OAuth e inicio de sesión"]
        T --> E["catalog.py · entries.py<br/>búsqueda, registro<br/>y resúmenes"]
        E --> K
        K --> H["client.py<br/>httpx, caché, errores"]
    end

    H -- "REST + token Bearer" --> A[("API de Solidtime")]
```

| Módulo | Responsabilidad |
|---|---|
| [`server.py`](src/solidtime_mcp/server.py) | `MCPServer` del SDK oficial: herramientas, modelos de salida, anotaciones, `instructions` y transportes. Un único cliente HTTP compartido mediante `lifespan`. |
| [`auth.py`](src/solidtime_mcp/auth.py) | Servidor de autorización OAuth 2.1 de un único usuario: registro de clientes, inicio de sesión, tokens y revocación, sobre las rutas del SDK. |
| [`tracking.py`](src/solidtime_mcp/tracking.py) | Bloques de trabajo: abrir, alargar, cambiar de tarea y cerrar por agente. |
| [`catalog.py`](src/solidtime_mcp/catalog.py) | Buscar proyectos, tareas y clientes, y crearlos sin duplicar. |
| [`entries.py`](src/solidtime_mcp/entries.py) | Tiempo pasado: registrar con aviso de solapes, listar, corregir, borrar y resumir con importes. |
| [`resolve.py`](src/solidtime_mcp/resolve.py) | Búsqueda tolerante de proyectos y tareas, por niveles, con candidatos si hay ambigüedad. |
| [`timeutil.py`](src/solidtime_mcp/timeutil.py) | Conversión entre la hora local del usuario y el formato UTC de la API. |
| [`client.py`](src/solidtime_mcp/client.py) | Cliente de la API: contexto del usuario, listados paginados con caché y traducción de errores. |

## Herramientas

| Herramienta | Tipo | Estado |
|---|---|---|
| `get_active_timer` | lectura | ✅ |
| `start_timer` | escritura | ✅ |
| `stop_timer` | escritura, idempotente | ✅ |
| `find_projects_and_tasks` | lectura | ✅ |
| `log_time` | escritura | ✅ |
| `list_time_entries` | lectura | ✅ |
| `summarize_time` | lectura | ✅ |
| `update_time_entry` | escritura, destructiva | ✅ |
| `delete_time_entry` | escritura, destructiva | ✅ |
| `create_project_or_task` | escritura, idempotente | ✅ |

Y un resource, `solidtime://projects`: los proyectos activos con su cliente y sus tareas pendientes,
para adjuntarlos como contexto (en Claude Code, con `@`) en vez de que el modelo tenga que buscarlos.

Algunas preguntas que responde `summarize_time` sin cargar entradas sueltas en el contexto:
"¿cuántas horas llevo esta semana?", "¿cuánto facturo a ACME en octubre a 40 €/h?", "¿qué tarea
nos ha llevado más?", "¿cuánto ha trabajado cada agente?" o, agrupando por descripción, las líneas
de una factura.

Y tres prompts, que Claude Code y claude.ai muestran como comandos para que nadie tenga que saber
cómo pedir lo frecuente. Cada uno indica al modelo qué herramientas usar y cómo responder:

| Prompt | Para qué |
|---|---|
| `weekly_summary` | Horas de la semana por proyecto y por día, y qué sigue abierto |
| `client_invoice` | Líneas de factura de un cliente en un mes, con importes, sin cambiar nada |
| `review_day` | Revisar un día: solapes, huecos y entradas incompletas, corrigiendo solo tras confirmar |

## Ejemplo

El usuario no pide "empieza un temporizador": las `instructions` del servidor indican al agente que
registre su propio trabajo y lo avise.

```text
Usuario: Vamos con la portada de la web corporativa, es la T-42.
Agente:  Registrando tiempo en "[T-42] Maquetar portada" (Web corporativa, ACME).
```

Llamada que hace el agente y respuesta estructurada del servidor:

```json
{
  "tool": "start_timer",
  "arguments": { "agent": "claude-code/web-acme", "description": "Maquetar portada", "task": "t42" }
}
```

```json
{
  "block": {
    "entry_id": "9b1e6c2a-5d1f-4c43-a0f8-2f6f0b7c1d10",
    "agent": "claude-code/web-acme",
    "description": "Maquetar portada",
    "project": "Web corporativa",
    "task": "[T-42] Maquetar portada",
    "client": "ACME",
    "start": "2026-12-04T10:02:00+01:00",
    "end": "2026-12-04T10:02:00+01:00",
    "minutes": 0
  },
  "extended": false,
  "closed_previous": null
}
```

## Puesta en marcha

Requisitos: Python 3.11 o superior, [uv](https://docs.astral.sh/uv/) y una instancia de Solidtime
(en la nube o autoalojada) con un token de API personal.

```bash
cp .env.example .env        # SOLIDTIME_API_TOKEN y, si no es local, SOLIDTIME_BASE_URL
uv sync
uv run pytest -q
```

Conectarlo a Claude Code:

```bash
claude mcp add solidtime -- uv --directory "$(pwd)" run solidtime-mcp
```

Probarlo en el MCP Inspector:

```bash
npx @modelcontextprotocol/inspector uv --directory "$(pwd)" run solidtime-mcp
```

Transporte Streamable HTTP, sin autenticación solo desde la propia máquina:

```bash
uv run solidtime-mcp --http   # http://127.0.0.1:3001/mcp
```

### Con Docker

El mismo servidor HTTP en un contenedor, junto a un Solidtime que ya corre en la máquina:

```bash
docker compose up -d --build
curl http://127.0.0.1:3001/health   # ok
claude mcp add --transport http solidtime http://127.0.0.1:3001/mcp
```

- La imagen se construye en dos etapas con uv, corre con un usuario sin privilegios, con el sistema
  de archivos en solo lectura y un healthcheck sobre `/health`. `.env` nunca entra en la imagen.
- El contenedor llega a Solidtime por `host.docker.internal`. Si Solidtime no está en el puerto
  8000, se indica con `SOLIDTIME_DOCKER_URL`, y Solidtime tiene que aceptar ese host
  (`TRUSTED_HOSTS=host.docker.internal` en su configuración).
- El puerto solo se publica en `127.0.0.1`; desde fuera se entra por el túnel.
- La protección contra DNS rebinding sigue activa aunque el servidor escuche en todas las
  interfaces: solo se aceptan `localhost`, el host público y los de `SOLIDTIME_MCP_ALLOWED_HOSTS`.

### Acceso remoto con OAuth y Tailscale Funnel o Cloudflare Tunnel

Con `SOLIDTIME_MCP_PUBLIC_URL` el servidor exige OAuth 2.1 en `/mcp` y publica los metadatos que
usan claude.ai y Claude Code para conectarse solos:

```bash
docker compose run --rm -it mcp solidtime-mcp hash-password   # SOLIDTIME_MCP_PASSWORD_HASH
docker compose --profile tailscale up -d --build   # https://solidtime-mcp.<tailnet>.ts.net
docker compose --profile tunnel up -d --build      # o Cloudflare Tunnel con dominio propio
```

Tailscale Funnel no necesita dominio: el contenedor se une a la tailnet y publica el servidor con
HTTPS en un nombre `*.ts.net` ([`deploy/tailscale-serve.json`](deploy/tailscale-serve.json)). Hace
falta Funnel y no solo la tailnet porque claude.ai llama desde los servidores de Anthropic.

1. El cliente descubre el servidor de autorización desde el `401` de `/mcp` y se registra.
2. El navegador abre `/login`, que muestra qué aplicación pide acceso y adónde volverá, y pide la
   contraseña (5 intentos cada 15 minutos).
3. El cliente canjea el código con PKCE y recibe un token de una hora y otro de refresco de 30
   días que rota en cada uso.

Decisiones de seguridad:

- Solo se registran clientes que vuelven a claude.ai, claude.com o loopback (más las URIs de
  `SOLIDTIME_MCP_REDIRECT_URIS`): un cliente ajeno no puede llevarse un código a su dominio.
- Los tokens son aleatorios y en disco solo se guarda su SHA-256; la contraseña solo como hash
  scrypt.
- Abrir hosts no locales sin autenticación hace fallar el arranque.
- Tailscale y Cloudflare salen hacia fuera: no hay puertos abiertos en el router, y sus
  contenedores solo reciben su propia clave, nunca el token de Solidtime.

### Configuración

| Variable | Obligatoria | Por defecto |
|---|---|---|
| `SOLIDTIME_API_TOKEN` | sí | |
| `SOLIDTIME_BASE_URL` | no | `http://localhost:8000` |
| `SOLIDTIME_ORGANIZATION_ID` | no | primera organización del usuario |
| `SOLIDTIME_MCP_HOST` | no | `127.0.0.1` (`0.0.0.0` en Docker) |
| `SOLIDTIME_MCP_PORT` | no | `3001` |
| `SOLIDTIME_MCP_ALLOWED_HOSTS` | no | solo `localhost`; otros exigen OAuth |
| `SOLIDTIME_MCP_PUBLIC_URL` | para OAuth | sin OAuth |
| `SOLIDTIME_MCP_PASSWORD_HASH` | con OAuth | |
| `SOLIDTIME_MCP_DATA_DIR` | no | `~/.solidtime-mcp` (`/data` en Docker) |
| `SOLIDTIME_MCP_REDIRECT_URIS` | no | claude.ai, claude.com y loopback |
| `TAILSCALE_AUTHKEY` | para Tailscale, la primera vez | |
| `TAILSCALE_HOSTNAME` | no | `solidtime-mcp` |
| `CLOUDFLARE_TUNNEL_TOKEN` | para Cloudflare | |

## Tests

```bash
uv run pytest -q        # tests en memoria, sin red ni Solidtime
uv run ruff check .     # lint
```

Los tests conectan un cliente MCP real al servidor en memoria y sustituyen la API por un Solidtime
falso con estado ([`tests/fake_solidtime.py`](tests/fake_solidtime.py)), así que prueban el
recorrido completo: argumentos del modelo, resolución, llamadas a la API y respuesta estructurada.

## Hoja de ruta

- [x] Registro de tiempo por bloques con varios agentes en paralelo
- [x] Resolución de nombres e IDs de tarea, hora local, errores accionables
- [x] Búsqueda, registro de tiempo pasado, corrección, resúmenes e importes
- [x] Proyectos expuestos también como resource MCP
- [x] Transporte HTTP en contenedor Docker con protección contra DNS rebinding
- [x] Autenticación OAuth 2.1 y acceso desde internet con Tailscale Funnel o Cloudflare Tunnel
- [ ] Evaluaciones del catálogo con Claude frente a un modelo local
- [ ] Publicación en PyPI y en el MCP Registry

## Licencia

[MIT](LICENSE)
