# Ficha 2026-12-27 — nuwa-ids en la API de Python (paso 5, parte A: el validador)

- **Qué y por qué:** Diego entregó `nuwa-ids` (15 dic): reconoce y valida 71 identificadores de 30 países + LEI y MRZ, y compara lo que codifica el ID con el sujeto. En el BFF ya está aislado (`lib/ids`, commit 428676e, en main). Su README pide portarlo usando `fixtures.json` como batería. Ulises aprobó el 27 dic empezar el paso 5 en dev: (A) portar el validador a Python, (B) usarlo en alta de entidades y cruce con listas, (C) exponer el catálogo para el campo «Otro identificador».
- **Esta parte (A):** solo el módulo `cdk/lambdas/nuwa_ids/` y sus pruebas. Nada lo invoca todavía.
- **Capa:** código API (Lambda), módulo nuevo.
- **Impacto en el reporte:** ninguno en esta parte. Costo por consulta: ninguno.
- **Capacidades que toca:** ninguna. No quita nada (`entity_helpers.normalize_identifier` y `watchlist_match` siguen igual).
- **Decisiones de Ulises que aplica:** el validador solo da contexto; el riesgo sale del prompt o del árbol. Descartar una coincidencia solo si la fuente trae otro RFC/CURP (regla 21 dic); «descartado» por fecha/sexo del validador no se usa como descarte automático.
- **Equivalencia:** mismas funciones (`identify`, `find_identifiers`, `validate_id`, `compare_with_subject`) con los mismos textos de error y la misma salida JSON (llaves en camelCase como el BFF). Pruebas: las de Diego portadas + diferenciales de python-stdnum (5,443 casos) + un «golden» generado con la versión TypeScript del BFF que compara salida completa.
- **Diferencia conocida:** `start`/`end` en `find_identifiers` cuentan caracteres Unicode; en TypeScript cuentan unidades UTF-16 (solo difieren con emojis u otros caracteres fuera del plano básico).
- **Datos sensibles:** SSN, Aadhaar, TFN, NINO, RRN y NIR se reconocen pero no deben guardarse sin base legal (README de Diego).
- **Ambientes:** local; no se despliega solo. La parte B decide dónde se invoca y va a dev con su propia ficha.
- **Rollback:** borrar la carpeta; nada depende de ella.
- **Pruebas base (main fc6cdad, python3 3.9 local):** 264 pasan, 5 fallan (preexistentes: mocks de `nuwa_pg_dispatch`/`nuwa_config`, entities, sources), 25 se saltan.
