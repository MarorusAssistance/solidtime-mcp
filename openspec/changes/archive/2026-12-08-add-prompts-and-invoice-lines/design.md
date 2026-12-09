## Context

MCP distingue herramientas (las elige el modelo) y prompts (los elige el usuario, como comandos). Un prompt devuelve mensajes que se insertan en la conversación. La API de agregados de Solidtime ya admite agrupar por `description`.

## Goals / Non-Goals

**Goals:**
- Que cualquier persona pueda pedir los informes frecuentes sin saber cómo se formulan.
- Que un modelo pequeño reciba los pasos exactos: qué herramienta, con qué parámetros y qué formato de respuesta.

**Non-Goals:**
- Lógica nueva en los prompts: solo orquestan herramientas existentes.

## Decisions

- **Prompts como guion de herramientas**: cada prompt nombra las herramientas y parámetros a usar y el formato de la respuesta, y recuerda pedir confirmación antes de cambiar datos.
- **Fechas calculadas en el servidor**: `client_invoice` recibe el mes como `YYYY-MM` y el servidor calcula el primer y el último día, así el modelo no tiene que hacerlo. Un mes mal escrito no da error (el cliente solo mostraría un fallo genérico): el mensaje pide al modelo que pregunte por el mes con el formato correcto.
- **Pocos prompts**: tres casos frecuentes; más comandos dificultan elegir.
- **Descripción sin texto** se agrupa como "(no description)", para que se vea qué falta por describir antes de facturar.

## Risks / Trade-offs

- Agrupar por descripción separa entradas con textos casi iguales ("Maquetar portada" y "maquetar portada"). El prompt de factura pide al modelo que las señale para unificarlas.
