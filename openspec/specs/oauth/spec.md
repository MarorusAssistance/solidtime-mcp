# oauth Specification

## Purpose
Protege el transporte HTTP con OAuth 2.1 para un único usuario, de forma compatible con el conector de claude.ai y con Claude Code.
## Requirements
### Requirement: Autorización activada por URL pública
Con `SOLIDTIME_MCP_PUBLIC_URL` y `SOLIDTIME_MCP_PASSWORD_HASH` configurados, el servidor SHALL exigir un token de acceso en `/mcp` y SHALL publicar los metadatos de recurso protegido y de servidor de autorización.

#### Scenario: Sin token
- **WHEN** se llama a `/mcp` sin token
- **THEN** responde `401` con `WWW-Authenticate` que apunta a los metadatos del recurso

#### Scenario: Configuración incompleta
- **WHEN** hay URL pública pero falta o no es válido el hash de la contraseña
- **THEN** el arranque falla indicando cómo generarlo

#### Scenario: URL pública sin HTTPS
- **WHEN** la URL pública es `http` y no es local
- **THEN** el arranque falla

### Requirement: Registro de clientes con URIs permitidas
El servidor SHALL aceptar el registro dinámico de clientes solo si todas sus URIs de retorno son de claude.ai o claude.com, loopback o configuradas.

#### Scenario: Cliente de claude.ai
- **WHEN** se registra un cliente con `https://claude.ai/api/mcp/auth_callback`
- **THEN** se registra

#### Scenario: Dominio ajeno
- **WHEN** se registra un cliente con `https://evil.example/callback`
- **THEN** se rechaza con `invalid_redirect_uri`

### Requirement: Inicio de sesión del dueño
El servidor SHALL pedir la contraseña antes de emitir un código de autorización, mostrando el cliente y el dominio de retorno, y SHALL limitar los intentos fallidos.

#### Scenario: Contraseña correcta
- **WHEN** el dueño introduce la contraseña correcta
- **THEN** vuelve a la URI de retorno con un código y el `state` original

#### Scenario: Contraseña incorrecta
- **WHEN** se introduce una contraseña incorrecta
- **THEN** no se emite código y se vuelve a pedir

#### Scenario: Demasiados intentos
- **WHEN** ha habido 5 fallos en 15 minutos
- **THEN** se rechazan los intentos aunque la contraseña sea correcta

#### Scenario: Denegar
- **WHEN** el dueño pulsa denegar
- **THEN** vuelve a la URI de retorno con `access_denied`

### Requirement: Tokens
El servidor SHALL emitir tokens de acceso de una hora y de refresco de 30 días para su propio recurso, SHALL rotar el de refresco en cada uso y SHALL guardar solo el hash de los tokens.

#### Scenario: Flujo completo
- **WHEN** un cliente registrado completa autorización con PKCE y canjea el código
- **THEN** con el token de acceso puede llamar a las herramientas

#### Scenario: Refresco rotatorio
- **WHEN** se usa un token de refresco
- **THEN** se emite un par nuevo y el anterior deja de valer

#### Scenario: Código reutilizado
- **WHEN** se canjea dos veces el mismo código
- **THEN** el segundo canje se rechaza

#### Scenario: Recurso ajeno
- **WHEN** la autorización pide un `resource` que no es este servidor
- **THEN** se rechaza

#### Scenario: Revocación
- **WHEN** se revoca un token
- **THEN** su token de acceso y su token de refresco dejan de valer

