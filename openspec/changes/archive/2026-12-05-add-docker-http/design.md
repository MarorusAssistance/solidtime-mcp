## Context

`main()` arranca Streamable HTTP con `--http` en `127.0.0.1:3001` fijo. El SDK activa la protección contra DNS rebinding solo si la interfaz es de loopback; dentro de un contenedor hay que escuchar en `0.0.0.0` y la protección se apagaría sin avisar. Solidtime corre en otro compose (repo `solidtime-selfhost`) y publica su puerto en la máquina.

## Goals / Non-Goals

**Goals:**
- Una sola imagen que sirva igual en el Mac (Colima), en el mini PC y en la nube.
- Seguro por defecto: sin secretos en la imagen, sin root y sin escuchar fuera de la máquina mientras no haya autenticación.

**Non-Goals:**
- Autenticación, exposición a internet y orquestación con varias réplicas.

## Decisions

- **Configuración por entorno**: `SOLIDTIME_MCP_HOST` (por defecto `127.0.0.1`), `SOLIDTIME_MCP_PORT` (por defecto `3001`) y `SOLIDTIME_MCP_ALLOWED_HOSTS` (lista separada por comas). `--http` sigue siendo el interruptor de transporte. Así el contenedor no necesita argumentos y la configuración vive en un sitio.
- **DNS rebinding siempre activo**: el servidor construye `TransportSecuritySettings` él mismo en lugar de delegar en el SDK. Siempre se permiten `localhost` y `127.0.0.1` en cualquier puerto, más los hosts configurados (por ejemplo el dominio público cuando llegue el túnel). Los orígenes permitidos son los mismos hosts con `http` y `https`.
- **`/health`** con `custom_route`: responde `ok` sin llamar a Solidtime. Es una comprobación de vida del proceso; que Solidtime responda ya lo reportan las herramientas con errores accionables. El healthcheck del contenedor usa Python porque la imagen slim no trae curl.
- **Imagen**: etapa de build sobre la imagen oficial de uv con `uv sync --locked --no-dev --no-editable`; etapa final `python:3.12-slim` con solo el entorno virtual y un usuario `app`. Las dependencias se instalan antes de copiar el código para aprovechar la caché.
- **Conexión con Solidtime**: por `host.docker.internal` con `extra_hosts: host-gateway`, que funciona igual en Colima y en Linux. `SOLIDTIME_DOCKER_URL` cambia la URL sin tocar `.env` (que sigue sirviendo al modo stdio con `localhost`). Unirse a la red interna del compose de Solidtime acoplaría los dos repos al nombre de esa red.
- **Puerto publicado en `127.0.0.1`**: sin autenticación, el servicio no debe ser accesible desde la red local. Cuando haya autenticación y túnel, el túnel irá en la misma red de Docker y no hará falta publicar el puerto.

## Risks / Trade-offs

- Si Solidtime no publica su puerto en la máquina, `host.docker.internal` no llega. Se documenta la alternativa de unir la red.
- Solidtime rechaza con 400 los hosts que no son `APP_URL` ni están en `TRUSTED_HOSTS`. Su configuración necesita `TRUSTED_HOSTS=host.docker.internal`; el error llega al modelo con ese mismo texto.
- El servidor HTTP mantiene sesiones en memoria: un reinicio obliga a los clientes a reconectar. Aceptable con una sola réplica.
