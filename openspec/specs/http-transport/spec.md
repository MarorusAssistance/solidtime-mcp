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
El servidor SHALL rechazar peticiones MCP cuyo `Host` no sea `localhost`, `127.0.0.1` o uno de los hosts configurados, también cuando escucha en todas las interfaces.

#### Scenario: Host local
- **WHEN** llega una petición con `Host: localhost:3001`
- **THEN** se atiende

#### Scenario: Host desconocido
- **WHEN** llega una petición con `Host: evil.example`
- **THEN** se rechaza

#### Scenario: Host configurado
- **WHEN** `SOLIDTIME_MCP_ALLOWED_HOSTS` incluye `mcp.example.com` y llega una petición con ese host
- **THEN** se atiende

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

