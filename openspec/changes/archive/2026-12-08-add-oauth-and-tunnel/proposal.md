## Why

El servidor HTTP solo es accesible desde la propia máquina porque no tiene autenticación. Para usarlo desde claude.ai (el iPhone incluido) tiene que estar en internet, y claude.ai solo conecta servidores remotos con OAuth. Además, el servidor va a correr en un mini PC de casa sin abrir puertos en el router.

## What Changes

- El servidor actúa como su propio servidor de autorización OAuth 2.1 cuando se configura `SOLIDTIME_MCP_PUBLIC_URL`: metadatos de recurso protegido y de servidor de autorización, registro dinámico de clientes, PKCE, tokens de acceso de una hora y de refresco rotatorios.
- Inicio de sesión de un único usuario con contraseña, guardada solo como hash scrypt; comando `solidtime-mcp hash-password` para generarlo.
- Registro de clientes limitado a URIs de retorno permitidas: las de claude.ai y claude.com, loopback para clientes locales y las que se añadan por configuración.
- Clientes y tokens persistidos en SQLite en un volumen, guardando solo el hash de cada token.
- Abrir el servidor a hosts que no son locales exige autenticación.
- Servicio `tunnel` opcional en `compose.yaml` con Cloudflare Tunnel, para publicar el servidor sin abrir puertos.

No añade ni cambia herramientas MCP.

## Capabilities

### New Capabilities

- `oauth`: autorización OAuth 2.1 de un único usuario para el transporte HTTP.

### Modified Capabilities

- `http-transport`: hosts no locales solo con autenticación, el host público se permite solo, y túnel opcional.

## No objetivos

- Varios usuarios o roles: el servidor es de una persona y usa un único token de Solidtime.
- Delegar el inicio de sesión en un proveedor externo (GitHub, Cloudflare Access).
- Crear el túnel o el dominio en Cloudflare: se documenta, se hace en su panel.
- Autenticación en el modo stdio, que sigue siendo local.

## Impact

- Nuevo `src/solidtime_mcp/auth.py`; `server.py` construye el servidor con o sin autorización.
- `config.py`: comprobación de hosts frente a autenticación.
- `Dockerfile` y `compose.yaml`: volumen de datos y servicio `tunnel`.
- `.env.example`, `README.md`, `README.en.md` y `docs/diseno.md`.
- `tests/test_oauth.py`: flujo completo en memoria.
