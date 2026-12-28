# Ficha: regla RFC/CURP y contexto de nuwa-ids en la alerta temprana de listas (paso 5, punto 3)

- **Fecha:** 27 dic 2026.
- **Pidió:** Diego (tarea de identificadores).
- **Aprobó:** Ulises, el 27 dic: «Punto 3 a dev».
- **Qué y por qué:** los reportes aplican desde el 21 dic la regla RFC/CURP de Ulises (`lib/subject-identifier-check.ts`
  del BFF): se descarta solo si la fuente trae OTRO RFC o CURP completo y válido. La alerta temprana de listas
  (`watchlist_names.compare_ids`, del 20 oct) sigue descartando en silencio en cuatro casos:
  - Cuando solo cambia la homoclave.
  - Cuando el dígito verificador no corresponde (posible error de captura).
  - Cuando el RFC del sujeto no cuadra con la CURP de la lista.
  - Cuando la entidad y la lista tienen documentos del mismo tipo genérico de distintos países (p. ej. una cédula de
    Colombia contra una de Venezuela).

## Cambios (API, Lambdas de watchlist)

1. **`identifier_rule.py` (nuevo).** Port de `compareSubjectIdentifier` y `subjectIdentifierNote` del BFF, con los
   mismos resultados (`same`, `other`, `review`, `none`) y los mismos textos. Una regla, un cálculo: la prueba usa los
   casos del BFF.
2. **`watchlist_names.compare_ids`:**
   - RFC/CURP: `other` descarta, como hoy. `review` ya no descarta: la coincidencia queda «por revisar» (media) con la
     nota de la regla. `none` no decide.
   - El caso RFC contra CURP que coinciden en sus primeros 10 caracteres sigue igual: es un indicio.
   - Otro identificador: si la entidad lo guardó con código del catálogo (paso 5B) y la lista dice de qué país es el
     documento, solo descarta si es del mismo país y válido para ese identificador. Sin código, se compara como hoy.
3. **`watchlist_index.evaluate`:** con `review` y algún nivel de nombre, la alerta es media, con
   `matched_by = "id_review"` («identificador por revisar»).
4. **Contexto para el analista (`identifierNote` en el detalle y en la descripción de la alerta):**
   - Qué codifica el RFC/CURP de la lista: fecha, sexo y entidad.
   - El resultado de la regla, si la entidad tiene RFC/CURP.
   - Si la lista trae fecha de nacimiento y el RFC/CURP de la entidad indica otra, se dice, pero no se descarta.

## Impacto

| Rubro | Impacto |
|---|---|
| Nivel de riesgo | Ninguno en reportes. |
| Alertas de listas | Pueden salir alertas medias «por revisar» que antes se descartaban en silencio. Ninguna alerta que sale hoy deja de salir. |
| Identidad y homónimos | Se aplica en las alertas la misma regla que en los reportes. |
| Textos al cliente | Nota nueva en las alertas. |
| Datos personales | La nota repite el RFC/CURP de la lista, que ya se muestra en `idsShown`. |
| Cifras, expedientes, entidades relacionadas | Ninguno. |
| Costo por consulta | Ninguno. |

- **Decisiones de Ulises que aplica:** regla RFC/CURP del 21 dic y sin reglas duras (29 nov).

## Ambientes

- Código de watchlist: dev y prod corren el del 20 oct (SOL313).
- El stack de watchlist de dev escribe en la BD de prod, pero solo crea alertas del cliente QA (folio 8).
- Se despliega solo `NuwaWatchlistStack-dev`, con `cdk diff` limpio (solo código).
- Rollback: redesplegar el commit anterior en `NuwaWatchlistStack-dev`.

## Pruebas

- `tests/test_identifier_rule.py` con los casos de la regla del BFF.
- `test_watchlist_*` actualizados donde cambia la decisión, cada uno con su caso.
- Suite completa de la API.
- En dev: corrida del match de dev (solo cliente QA) y revisión de las alertas nuevas que cree.

## Ajuste del 28 dic 2026: la búsqueda devuelve la nota

- En prod (SOL325), `POST /v1/watchlist/search` decidía bien (Medio «por revisar» o Alto), pero no devolvía `identifierNote`, porque `match_to_api` no lo incluía. Las alertas sí la llevan.
- Cambio: `match_to_api` agrega `identifierNote` solo cuando hay nota. Las respuestas sin nota quedan iguales. El BFF no usa esta ruta (solo `/status`).
- Prueba: `tests/test_watchlist_api_search.py`, con el caso (a) de SOL325.
- Despliegue: `NuwaWatchlistStack-dev`, luego `-prod`, con el mismo contexto y `cdk diff` limpio (solo código). Rollback: `2193bca`.
