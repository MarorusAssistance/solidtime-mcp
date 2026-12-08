## 1. Transporte HTTP

- [x] 1.1 Ajustes HTTP en `config.py` con validación del puerto y sus tests
- [x] 1.2 Seguridad de transporte construida por el servidor y sus tests
- [x] 1.3 Ruta `/health` y su test

## 2. Contenedor

- [x] 2.1 `Dockerfile` multietapa con usuario sin privilegios y healthcheck
- [x] 2.2 `.dockerignore` sin `.env` ni archivos locales
- [x] 2.3 `compose.yaml` publicado en `127.0.0.1` y conectado a Solidtime por `host.docker.internal`

## 3. Verificación y documentación

- [x] 3.1 Tests, lint y `openspec validate --strict` en verde
- [x] 3.2 Prueba real con Colima: imagen sin `.env`, contenedor sano, herramientas contra Solidtime local
- [x] 3.3 `.env.example`, `README.md` y `README.en.md`
