## 1. Servidor

- [x] 1.1 Fábrica `create_server(auth)` sin cambiar el comportamiento en stdio; tests en verde
- [x] 1.2 Hosts no locales solo con autenticación y host público permitido; tests

## 2. OAuth

- [x] 2.1 Hash de contraseña scrypt y comando `hash-password`; tests
- [x] 2.2 Configuración desde el entorno con validación; tests
- [x] 2.3 Almacén SQLite de clientes y tokens por hash
- [x] 2.4 Proveedor: registro con URIs permitidas, autorización, códigos, tokens, refresco y revocación
- [x] 2.5 Página de inicio de sesión con límite de intentos y cabeceras de seguridad
- [x] 2.6 Tests del flujo completo en memoria

## 3. Contenedor y túnel

- [x] 3.1 Volumen de datos en `Dockerfile` y `compose.yaml`
- [x] 3.2 Servicio `tunnel` con perfil propio

## 4. Verificación y documentación

- [x] 4.1 Tests, lint y `openspec validate --strict` en verde
- [x] 4.2 Prueba real del flujo OAuth contra el contenedor con Colima
- [x] 4.3 `.env.example`, `README.md`, `README.en.md`, `docs/diseno.md` y guía local del túnel
