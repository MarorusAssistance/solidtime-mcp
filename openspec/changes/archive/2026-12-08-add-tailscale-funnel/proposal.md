## Why

El dueño ya usa Tailscale para conectar sus dispositivos. Tailscale Funnel publica un servicio en internet con HTTPS en un nombre `*.ts.net`, sin dominio propio ni puertos abiertos, y es lo que necesita claude.ai, cuyas peticiones salen de los servidores de Anthropic y no pueden entrar en la red privada de Tailscale.

## What Changes

- Servicio `tailscale` opcional en `compose.yaml`, con perfil propio, que se une a la tailnet y publica el servidor con Funnel.
- Configuración de Serve en `deploy/tailscale-serve.json` que reenvía al servidor por la red de Docker.
- Cloudflare Tunnel se mantiene como alternativa para quien tenga dominio propio.

No añade ni cambia herramientas MCP.

## Capabilities

### New Capabilities

Ninguna.

### Modified Capabilities

- `http-transport`: publicación también con Tailscale Funnel.

## No objetivos

- Acceso solo por la tailnet sin Funnel: claude.ai no llegaría.
- Configurar la tailnet (certificados HTTPS, permiso de Funnel, claves): se documenta, se hace en el panel de Tailscale.

## Impact

- `compose.yaml` y nuevo `deploy/tailscale-serve.json`.
- `.env.example`, `README.md` y `README.en.md`.
