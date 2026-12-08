## ADDED Requirements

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
