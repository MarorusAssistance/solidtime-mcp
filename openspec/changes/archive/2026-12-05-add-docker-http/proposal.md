## Why

El servidor solo se usa como proceso local que lanza Claude Code por stdio. Para usarlo desde otros clientes (claude.ai en el móvil, un orquestador, un modelo local) tiene que correr como servicio HTTP siempre encendido. El primer destino es un mini PC en casa con Docker; la nube queda para después y debe ser el mismo contenedor.

## What Changes

- Configuración del transporte HTTP por variables de entorno: interfaz, puerto y hosts permitidos.
- Protección contra DNS rebinding siempre activa, también al escuchar en todas las interfaces dentro del contenedor.
- Ruta `/health` para comprobar que el servicio está vivo.
- `Dockerfile` multietapa con uv, usuario sin privilegios y healthcheck.
- `compose.yaml` para levantar el servidor junto a un Solidtime que ya corre en la misma máquina, publicado solo en `127.0.0.1` mientras no haya autenticación.
- `.dockerignore` para que `.env` y archivos locales nunca entren en la imagen.

No añade ni cambia herramientas MCP.

## Capabilities

### New Capabilities

- `http-transport`: servidor MCP por Streamable HTTP, configurable y empaquetado en contenedor.

### Modified Capabilities

Ninguna.

## No objetivos

- Autenticación del transporte (siguiente change, pensado para OAuth de claude.ai).
- Exponer el servidor a internet (Cloudflare Tunnel, siguiente change).
- Despliegue en la nube o en el mini PC; aquí solo queda listo para llevarlo.
- Empaquetar Solidtime: sigue en su propio compose.

## Impact

- `src/solidtime_mcp/config.py` y `server.py`: ajustes HTTP, seguridad de transporte y `/health`.
- Nuevos `Dockerfile`, `.dockerignore` y `compose.yaml`.
- `.env.example`, `README.md`, `README.en.md`: variables y cómo levantarlo con Docker.
- `tests/`: configuración HTTP y `/health`.
