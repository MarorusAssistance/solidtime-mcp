## Context

El SDK trae las piezas de OAuth: rutas de metadatos, `/authorize`, `/token`, `/register` y `/revoke`, verificación de PKCE y del `redirect_uri`, y el middleware que exige el token en `/mcp`. Falta el proveedor: quién inicia sesión, dónde se guardan clientes y tokens, y qué clientes pueden registrarse. La autorización se pasa al construir `MCPServer`, pero las herramientas se registran con decoradores sobre una instancia de módulo.

## Goals / Non-Goals

**Goals:**
- Funcionar con el conector de claude.ai y con Claude Code sin configuración especial en el cliente.
- Seguro por defecto: sin contraseñas en claro, sin tokens en claro en disco, y sin servidor abierto a internet sin autenticación.

**Non-Goals:**
- Multiusuario, proveedores de identidad externos y alta disponibilidad.

## Decisions

- **Servidor de autorización propio** en lugar de Auth0, Keycloak o Cloudflare Access: es un único usuario y así no hay dependencias externas ni cuentas que mantener. El emisor es la URL pública y el recurso es `URL pública + /mcp`.
- **Fábrica `create_server(auth)`**: las herramientas se registran en una lista con decoradores propios y `create_server` construye un `MCPServer` con o sin autorización. `mcp = create_server()` sigue existiendo para stdio y los tests. Se evita tocar atributos privados del SDK.
- **Inicio de sesión**: `/authorize` guarda la petición en memoria (10 minutos) y redirige a `/login`, que muestra qué cliente pide acceso y a qué dominio volverá, y pide la contraseña. Se verifica con scrypt en un hilo y comparación en tiempo constante. Tras 5 fallos en 15 minutos se bloquean los intentos hasta que pase la ventana. La página no se puede incrustar (`frame-ancestors 'none'`) y no se cachea.
- **Lista de URIs de retorno**: el registro dinámico está abierto, como exige claude.ai, pero solo acepta las URIs de retorno de claude.ai y claude.com, loopback (`localhost`, `127.0.0.1`) en cualquier puerto, y las de `SOLIDTIME_MCP_REDIRECT_URIS`. Así, aunque alguien registre un cliente y engañe al dueño para iniciar sesión, el código nunca llega a un dominio suyo.
- **Tokens opacos** aleatorios de 32 bytes, guardados por su SHA-256. Acceso de una hora, refresco de 30 días que rota en cada uso; revocar uno revoca su familia. Los códigos de autorización viven 5 minutos en memoria y son de un solo uso.
- **Recurso**: si el cliente indica `resource`, tiene que ser el de este servidor (`invalid_target` si no). Todos los tokens se emiten para ese recurso y el SDK lo comprueba en cada petición.
- **SQLite** en `SOLIDTIME_MCP_DATA_DIR` (`/data` en el contenedor, en un volumen): clientes y tokens sobreviven a reinicios sin servicios extra. Antes de registrar se borran los clientes de más de un día que nunca obtuvieron token, y hay un tope de 100.
- **Hosts**: la URL pública se añade sola a los hosts permitidos. `SOLIDTIME_MCP_ALLOWED_HOSTS` sin autenticación hace fallar el arranque, para que no se pueda exponer el servidor sin querer.
- **Cloudflare Tunnel** como servicio `tunnel` con perfil propio en `compose.yaml`: el conector sale hacia Cloudflare, no se abren puertos y Cloudflare pone el HTTPS. El túnel apunta a `http://mcp:3001` por la red de Docker.

## Risks / Trade-offs

- Con autenticación, todos los clientes deben usar la URL pública: los metadatos anuncian ese recurso y un cliente que conecte por `localhost` vería un recurso distinto.
- El bloqueo tras fallos es global: alguien podría impedir el inicio de sesión durante 15 minutos. Aceptable para un único usuario; los tokens ya emitidos siguen funcionando.
- El registro dinámico abierto permite crear clientes sin iniciar sesión; el tope y la limpieza acotan el crecimiento.
