## MODIFIED Requirements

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

## ADDED Requirements

### Requirement: Publicación por túnel
`compose.yaml` SHALL ofrecer un servicio opcional de Cloudflare Tunnel que publique el servidor sin abrir puertos, y que solo arranque cuando se pide expresamente.

#### Scenario: Sin perfil
- **WHEN** se levanta `compose.yaml` sin el perfil `tunnel`
- **THEN** solo arranca el servidor MCP

#### Scenario: Con perfil
- **WHEN** se levanta con el perfil `tunnel` y un token de túnel
- **THEN** el túnel reenvía el tráfico al servidor por la red de Docker
