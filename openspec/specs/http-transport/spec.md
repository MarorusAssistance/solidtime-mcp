# http-transport Specification

## Purpose
Permite usar el servidor como servicio HTTP siempre encendido, configurable por entorno y empaquetado en un contenedor, sin perder la protección contra DNS rebinding.
## Requirements
### Requirement: Configuración HTTP por entorno
El servidor SHALL leer la interfaz, el puerto y los hosts permitidos del transporte HTTP de `SOLIDTIME_MCP_HOST`, `SOLIDTIME_MCP_PORT` y `SOLIDTIME_MCP_ALLOWED_HOSTS`, con `127.0.0.1`, `3001` y ninguno extra por defecto.

#### Scenario: Valores por defecto
- **WHEN** se arranca con `--http` sin esas variables
- **THEN** escucha en `127.0.0.1:3001`

#### Scenario: Puerto no numérico
- **WHEN** `SOLIDTIME_MCP_PORT` no es un número
- **THEN** el arranque falla con un mensaje que nombra la variable

### Requirement: Protección contra DNS rebinding
El servidor SHALL rechazar peticiones MCP cuyo `Host` no sea `localhost`, `127.0.0.1`, el de la URL pública o uno de los hosts configurados, también cuando escucha en todas las interfaces. Configurar hosts no locales sin autenticación SHALL hacer fallar el arranque.

#### Scenario: Host local
- **WHEN** llega una petición con `Host: localhost:3001`
- **THEN** se atiende

#### Scenario: Host desconocido
- **WHEN** llega una petición con `Host: evil.example`
- **THEN** se rechaza

#### Scenario: Host configurado
- **WHEN** `SOLIDTIME_MCP_ALLOWED_HOSTS` incluye `mcp.example.com`, hay autenticación y llega una petición con ese host
- **THEN** se atiende

#### Scenario: Host público
- **WHEN** la URL pública es `https://mcp.example.com` y llega una petición con ese host
- **THEN** se atiende sin configurarlo aparte

#### Scenario: Hosts abiertos sin autenticación
- **WHEN** `SOLIDTIME_MCP_ALLOWED_HOSTS` tiene valor y no hay URL pública
- **THEN** el arranque falla explicando que hace falta autenticación

### Requirement: Comprobación de vida
El servidor SHALL responder `200` en `GET /health` sin llamar a Solidtime.

#### Scenario: Servicio vivo
- **WHEN** se pide `/health`
- **THEN** responde `200` con `ok`

### Requirement: Imagen de contenedor
La imagen SHALL ejecutar el servidor HTTP con un usuario sin privilegios, SHALL incluir un healthcheck sobre `/health` y SHALL NOT contener `.env` ni archivos locales.

#### Scenario: Arranque con compose
- **WHEN** se levanta `compose.yaml` con un `.env` válido y Solidtime en marcha en la máquina
- **THEN** el servicio queda sano, publicado solo en `127.0.0.1` y las herramientas responden con datos de Solidtime

### Requirement: Publicación por túnel
`compose.yaml` SHALL ofrecer un servicio opcional de Cloudflare Tunnel que publique el servidor sin abrir puertos, y que solo arranque cuando se pide expresamente.

#### Scenario: Sin perfil
- **WHEN** se levanta `compose.yaml` sin el perfil `tunnel`
- **THEN** solo arranca el servidor MCP

#### Scenario: Con perfil
- **WHEN** se levanta con el perfil `tunnel` y un token de túnel
- **THEN** el túnel reenvía el tráfico al servidor por la red de Docker

### Requirement: Publicación con Tailscale Funnel
`compose.yaml` SHALL ofrecer un servicio opcional de Tailscale que publique el servidor con Funnel en un nombre `*.ts.net` con HTTPS, que solo arranque cuando se pide expresamente y que conserve su identidad en un volumen.

#### Scenario: Sin perfil
- **WHEN** se levanta `compose.yaml` sin el perfil `tailscale`
- **THEN** no arranca el servicio de Tailscale

#### Scenario: Con perfil
- **WHEN** se levanta con el perfil `tailscale` y una clave de autenticación
- **THEN** el servicio se une a la tailnet y Funnel reenvía el tráfico HTTPS al servidor por la red de Docker

#### Scenario: Reinicio
- **WHEN** el servicio se reinicia
- **THEN** conserva la misma máquina en la tailnet sin volver a usar la clave

