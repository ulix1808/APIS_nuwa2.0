# Ficha: nuwa-ids al guardar entidades y catálogo para «Otro identificador» (paso 5, parte B)

- **Fecha:** 27 dic 2026 · **Pidió:** Diego (tarea de identificadores) · **Aprobó:** Ulises («avanza», 27 dic, puntos 1 y 2 en dev).
- **Qué y por qué:** hoy el RFC, la CURP y el «Otro identificador» se guardan sin revisar. Un RFC con un dígito mal
  capturado o un RFC de empresa en una persona no se nota hasta que el cruce con listas falla. El «Otro identificador»
  solo tiene 5 tipos genéricos, así que no se puede validar contra el formato del país.

## Cambios

1. **API (`entity_id_checks.py`, nuevo).** Al crear o editar una entidad, la respuesta trae `identifierWarnings`
   (lista de `{field, code, value, message}`). **No rechaza ni cambia nada de lo guardado**: solo avisa.
   - RFC: estructura y dígito verificador; RFC de persona moral en persona física (y al revés).
   - CURP: estructura y verificador; CURP capturada en una empresa.
   - Iniciales: si la clave del nombre del RFC/CURP no corresponde al nombre, aviso «revisar» (indicio, no descarta).
   - «Otro identificador» con `code` del catálogo: valida contra ese identificador del país.
2. **API (`nuwa_entities_pg.normalize_other_ids`).** Acepta y guarda `code` (p. ej. `CO_NIT`). Si viene `code`, el
   `type` genérico sale del catálogo (`tipoLista`), para que el cruce con OFAC siga comparando igual que hoy.
   Se agregan los tipos `ssn` y `uscc`, que OFAC ya usa.
3. **BFF.** El selector de «Otro identificador» lista los 5 tipos genéricos y, por país, los identificadores del
   catálogo de Diego (sin México, que tiene sus campos, ni MRZ). Aviso en línea, sin bloquear, si el número no tiene el
   formato. No hace falta endpoint nuevo: el BFF ya tiene `lib/ids` y su catálogo.

## Impacto en el reporte

| Rubro | Impacto |
|---|---|
| Nivel de riesgo | Ninguno. |
| Cifras o conteos | Ninguno. |
| Textos al cliente | Avisos nuevos en la ficha de la entidad al editar. |
| Identidad y homónimos | El `type` de los IDs con `code` sale del catálogo. Los IDs ya guardados no cambian. |
| Listas y sanciones | El cruce compara igual que hoy. Un ID por país con su `type` correcto confirma más coincidencias de OFAC. |
| Expedientes legales | Ninguno. |
| Entidades relacionadas | Ninguno. |
| Datos personales | Los avisos solo repiten el valor que capturó el usuario. |
| Costo por consulta | Ninguno. |

- **Capacidades:** alta y edición de entidades, «Otro identificador» (alerta temprana de listas). No se quita nada.
- **Decisiones de Ulises:** no hay reglas duras (solo avisos); regla RFC/CURP del 21 dic sin cambio (eso es la parte C).

## Ambientes y despliegue

- Versión de la API (SOL313, 27 dic):
  - prod = `11e1e1c` (`release/prod-siger-2-e2d9404`);
  - dev = `908b860` (`feat/siger-lookups`).
  - `origin/main` (`fc6cdad`) no es lo que corre en prod.
- La rama `feat/ids-api` sale de `11e1e1c`. Para dev se integra en una rama `dev/ids-api` = `908b860` + estos commits,
  para no quitarle a dev los 4 commits de monitoring-worker.
- Orden: primero la API en dev (`Nuwa2ApiStack-dev`), luego el BFF en dev.
- Rollback: redesplegar `908b860` en dev (y `11e1e1c` en prod, cuando toque). Con la API vieja, los `code` se pierden
  al guardar, pero el `type` y el número quedan.

## Pruebas

- API: pruebas nuevas en `tests/test_entity_id_checks.py` y la suite completa. Base `11e1e1c`: 293 pasan y 5 fallan
  (mocks viejos).
- BFF: pruebas unitarias, tsc (base 118), `next build`.
- En dev: editar una entidad de QA con un NIT de Colombia, recargar y verificar que se guarden el tipo y el código.
