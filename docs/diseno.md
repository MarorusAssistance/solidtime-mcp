# Diseño de herramientas

Este documento explica qué herramientas expone el servidor, por qué esas y no otras, y las
decisiones que comparten. El comportamiento exacto de lo implementado está en las specs de
[`openspec/specs/`](../openspec/specs/).

## Principio: herramientas por intención, no por endpoint

La API de Solidtime tiene más de 80 operaciones. Una herramienta por operación haría que un modelo
local con 8k de contexto no pudiera ni leer el catálogo, y que cualquier modelo tuviera que
encadenar varias llamadas y manejar UUID para algo tan simple como "apunta 2 horas a ACME ayer".

El catálogo parte de frases reales de uso, agrupadas por lo que acaban haciendo en Solidtime. El
objetivo es 10 herramientas o menos.

| Intención | Ejemplos | Herramienta |
|---|---|---|
| Qué está en marcha y qué hora es | "¿Qué tengo en marcha?", "¿Cuánto llevo?" | `get_active_timer` |
| Empezar, cambiar de tarea o seguir con ella | El agente al empezar a trabajar en algo | `start_timer` |
| Parar | "Lo dejo por hoy", "Paré a las 7" | `stop_timer` |
| Apuntar bloques pasados | "Apunta 2 h a ACME ayer por la tarde" | `log_time` |
| Revisar entradas concretas | "¿Qué he apuntado hoy?" | `list_time_entries` |
| Corregir o borrar | "Ese acabó a las 7, no a las 9" | `update_time_entry`, `delete_time_entry` |
| Totales e importes | "¿Cuántas horas para ACME en octubre?", "¿Cuánto facturo a 40 €/h?" | `summarize_time` |
| Encontrar proyectos y tareas | "¿Qué tareas tenemos pendientes?", "¿Era la T-41 o la T-42?" | `find_projects_and_tasks` |
| Crear lo que falta | "No existe, créalo" | `create_project_or_task` |

Fuera del MCP, a propósito:

- **Facturas**: la API no las tiene. `summarize_time` da horas e importes y la factura la genera
  otro componente con esos datos.
- **Configuración** (tarifas, miembros, organización), clientes, informes compartidos e
  importación: son poco frecuentes y se quedan en la web.
- **Sincronización con AFFiNE**: la hace un proceso nocturno que llama a la API directamente.

## Decisiones transversales

- **Nombres, no UUID.** El modelo pasa nombres aproximados y el servidor resuelve. Copiar UUID
  entre llamadas cuesta tokens y los modelos pequeños los copian mal.
- **Búsqueda tolerante.** Sin distinguir mayúsculas ni tildes, por fragmento y por ID de tarea de
  AFFiNE: "t42", "T-42" y "[T-42]" encuentran "[T-42] Maquetar portada".
- **Ambigüedad explícita.** Si un nombre encaja con varios o con ninguno, el error trae hasta cinco
  candidatos para que el agente pregunte en vez de adivinar.
- **Contexto del usuario en el servidor.** Organización, `member_id` y zona horaria se resuelven una
  vez. Si el usuario es owner, la API devolvería las horas de toda la organización; el servidor
  filtra siempre por su miembro.
- **`billable` desde el proyecto.** La API lo exige y no lo hereda; lo copia el servidor.
- **Hora local.** Los parámetros aceptan `YYYY-MM-DDTHH:MM` en la zona del perfil del usuario y el
  servidor convierte al formato UTC que exige la API. `get_active_timer` devuelve la hora actual
  para que incluso un modelo que no sabe qué día es pueda resolver "ayer".
- **Errores accionables.** Cada error dice qué cambiar. Heredan de `ToolError` porque el SDK 2.x
  oculta al modelo el mensaje de cualquier otra excepción.
- **Salida estructurada y anotaciones.** Cada herramienta devuelve un modelo Pydantic con
  `outputSchema` y declara si es de solo lectura, idempotente o destructiva.

## Bloques de trabajo en vez del temporizador

Solidtime solo permite un temporizador en marcha por usuario. Con varios agentes trabajando en
paralelo, cada uno pararía el temporizador del otro. Opciones valoradas:

| Opción | Problema |
|---|---|
| Fork de Solidtime sin la restricción | Toca API, endpoint de temporizador activo e interfaz; obliga a mantener una imagen propia |
| Un miembro de la organización por agente | Alta manual de miembros, y dos sesiones del mismo agente seguirían chocando |
| **Bloques de trabajo** (elegida) | Sin contador en vivo en la web |

Un bloque es una entrada **ya cerrada** que empieza con duración cero y cuyo fin se alarga mientras
el agente trabaja. Lleva dos etiquetas: `agent:<nombre>` y `mcp:open` mientras sigue abierto.

- `start_timer` hace de latido: con la misma tarea alarga el bloque; con otra, cierra el anterior y
  abre uno nuevo. Al agente le basta una herramienta para empezar, cambiar y seguir.
- Un bloque sin tocar más de 2 horas nunca se alarga sobre el hueco. Un agente caído o una noche de
  por medio no inflan horas.
- La identidad del agente vive solo en etiquetas. La descripción, que es lo que puede acabar en una
  factura, queda limpia.
- Las `instructions` del servidor indican al agente que registre su trabajo sin que se lo pidan y
  que avise en una línea al empezar o cambiar de tarea.

## Acceso remoto

claude.ai solo conecta servidores remotos con OAuth, y sus peticiones salen de los servidores de
Anthropic, así que el servidor tiene que estar en internet. Opciones valoradas:

| Opción | Problema |
|---|---|
| Proveedor externo (Auth0, Keycloak, Cloudflare Access) | Cuentas y servicios extra para un único usuario |
| Token fijo en cabecera | claude.ai no lo admite |
| **Servidor de autorización propio** (elegida) | Hay que implementar inicio de sesión y almacenamiento |

El SDK aporta las rutas estándar (metadatos, `/authorize`, `/token`, `/register`, `/revoke`) y las
comprobaciones de PKCE y `redirect_uri`. El servidor pone el resto:

- **Registro abierto pero acotado.** claude.ai se registra solo, así que el registro dinámico está
  abierto, pero solo acepta URIs de retorno de claude.ai, claude.com y loopback. Aunque alguien
  registre un cliente y consiga que el dueño inicie sesión, el código nunca llega a su dominio.
- **Un único usuario.** Contraseña guardada como hash scrypt, página de inicio de sesión que dice
  qué aplicación pide acceso y adónde volverá, y límite de intentos.
- **Tokens opacos.** Aleatorios, guardados por su SHA-256 en SQLite, de una hora el de acceso y de
  30 días el de refresco, que rota en cada uso. Todos se emiten para el recurso de este servidor.
- **Sin puertos abiertos.** En casa se publica con Tailscale Funnel (nombre `*.ts.net`, sin
  dominio) o con Cloudflare Tunnel (dominio propio). Los dos salen hacia fuera y ponen el HTTPS. Abrir el servidor a hosts no locales sin OAuth hace fallar el arranque.

## Estado

| Herramienta | Tipo | Estado |
|---|---|---|
| `get_active_timer` | lectura | implementada |
| `start_timer` | escritura | implementada |
| `stop_timer` | escritura, idempotente | implementada |
| `find_projects_and_tasks` | lectura | implementada |
| `log_time` | escritura | implementada |
| `list_time_entries` | lectura | implementada |
| `summarize_time` | lectura | implementada |
| `update_time_entry` | escritura, destructiva | implementada |
| `delete_time_entry` | escritura, destructiva | implementada |
| `create_project_or_task` | escritura, idempotente | implementada |

Además, el resource `solidtime://projects` expone los proyectos activos con su cliente y sus tareas
pendientes. Es contexto que decide adjuntar el usuario o la aplicación; la herramienta
`find_projects_and_tasks` es la vía cuando quien decide buscar es el modelo.

`summarize_time` puede agrupar por agente (usando las etiquetas de los bloques) para saber cuánto
ha trabajado cada uno, y por descripción para sacar las líneas de una factura.

## Prompts

Las herramientas las elige el modelo; los prompts los elige el usuario, y los clientes los muestran
como comandos. Hay tres, para los casos frecuentes que piden varias llamadas seguidas:
`weekly_summary`, `client_invoice` y `review_day`. Cada uno dice qué herramientas usar, con qué
parámetros y en qué formato responder, así que un modelo pequeño sigue los mismos pasos que uno
grande. Las fechas difíciles (primer y último día del mes, lunes y domingo de una semana) las
calcula el servidor. Si una fecha está mal escrita, el prompt pide al modelo que pregunte en vez de
fallar.
