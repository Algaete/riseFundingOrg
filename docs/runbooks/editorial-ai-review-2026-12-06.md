# Revisión de resultados de IA en el administrador

El administrador puede cargar un resultado de extracción, contrastar sus propuestas con la ficha y guardar decisiones y notas junto al borrador. La primera integración utiliza los resultados de los ensayos offline: abrir una ficha o cargar un informe no llama a OpenAI ni consume créditos. Los valores de la ficha se editan manualmente y conservan el flujo de aprobación editorial.

Para fuentes nuevas sin respuestas esperadas, usar la [extracción editorial independiente](editorial-extraction-2026-12-06.md). Ese flujo produce el mismo contrato, con un origen explícito y un aviso propio.

## Preparar e importar un informe

El exportador vuelve a interpretar las respuestas originales contra el plan congelado. No utiliza los valores de conveniencia de `score.json` ni exporta las respuestas esperadas de la evaluación.

```sh
python3 tools/offline_ai/editorial_export.py \
  --bundle artifacts/global-eligibility-20261206/inputs.json \
  --references database/Evaluation/global-geography-2026-12-06.expected.json \
  --run artifacts/global-eligibility-20261206/attempt-01 \
  --case gif-brazil-kenya \
  --output artifacts/gif-brazil-kenya.editorial.json
```

La salida debe ser un archivo nuevo. El exportador acepta informes con bloques de evidencia identificados y los campos `cashMax`, `currency`, `closeDate`, `applicantCountryEligible` y `projectCountryEligible`. El último par conserva por separado el país de registro de la entidad y el país del proyecto; no tiene un país predeterminado.

1. Abrir una ficha existente en borrador o rechazada, con sesión de administrador y MFA reciente.
2. Comprobar que la URL de origen del informe coincide exactamente con la fuente de la ficha. Crear primero una ficha si todavía no existe.
3. En **Revisión asistida por IA**, cargar el JSON de hasta 750.000 bytes.
4. Revisar el ámbito, las afirmaciones de ambas lecturas, sus condiciones y las citas. Abrir la fuente para comprobar que sigue siendo pertinente y vigente.
5. Registrar cada campo como pendiente, revisado o descartado, y explicar las decisiones en las notas. Editar los campos de la ficha cuando corresponda.
6. Usar **Guardar cambios**. El informe y las decisiones se guardan en la misma operación que la ficha; recargar permite consultar la revisión guardada.

“Revisado” registra una acción del editor. No convierte una incertidumbre en un valor conocido, no sustituye el alcance geográfico de la ficha y no aprueba su publicación. Una respuesta afirmativa sobre un país tampoco acredita la elegibilidad completa de una ONG. El informe GIF de ejemplo evalúa reglas geográficas; no demuestra que haya una convocatoria abierta.

## Integridad y persistencia

El contrato `editorial-ai-report-v1` incluye el ámbito consultado, el contexto geográfico, los segmentos de texto, hashes de origen y del plan, propuestas y citas. La interfaz comprueba la estructura y las citas; la API vuelve a validar el informe al guardar, incluyendo tamaños, tipos, consistencia de las propuestas, hashes y posiciones Unicode. Las posiciones cuentan puntos de código, como el evaluador Python, y no unidades UTF-16.

Cada revisión se vincula al identificador de la oportunidad, al `ETag` de partida y a su URL de origen. La actualización conserva `If-Match`, `Idempotency-Key`, autorización y estados editoriales existentes. El espacio de financiadores no puede enviar esta propiedad.

La revisión se conserva en el snapshot versionado y en la evidencia reservada `/editorialAiReview`, mediante `EvidenceJson` del procedimiento existente. No requiere migración ni permisos nuevos. La evidencia registra al editor y la fecha de guardado, con bloqueo manual y confianza sin valor; su método manual describe el registro editorial del informe importado, no una extracción humana de todas las afirmaciones. No ocupa los campos de evidencia críticos usados para publicar.

Una modificación posterior mantiene el informe histórico y lo muestra como anterior cuando cambia la fecha de actualización o la fuente. Para registrar nuevas decisiones hay que cargar y revisar un informe nuevamente. El control de versión del servidor rechaza intentos de guardar una revisión vinculada a otra versión.

Los hashes y citas prueban correspondencia con el texto importado, no autenticidad de la página ni corrección semántica. El administrador debe contrastar la fuente. Este paso no incluye generación desde una URL en la interfaz, aplicación automática de propuestas, extracción continua ni despliegue en Azure.

## Verificación reproducible

`database/Evaluation/editorial-review.synthetic.json` contiene datos de prueba con una exclusión explícita, una regla geográfica externa pendiente, montos contradictorios, moneda conocida, fecha desconocida y caracteres Unicode fuera del plano básico. Es compartido por las pruebas Python, .NET y navegador.

Las suites cubren exportación desde respuestas originales, rechazo de evidencia alterada, país o versión incorrectos, permisos, guardado sin cambios automáticos en los campos, recarga y revisión anterior. Playwright comprueba español e inglés, tema claro y oscuro, accesibilidad y pantallas de 390 y 1280 píxeles; sus rutas usan datos sintéticos y no acceden a producción.

El comprobador adicional usa los repositorios y procedimientos SQL reales:

```sh
dotnet build tools/FundingPlatform.AiEditorialSqlChecks --configuration Release
dotnet run --project tools/FundingPlatform.AiEditorialSqlChecks \
  --configuration Release --no-build -- --verify
```

Requiere `RF_AI_SQL_CONFIRMATION=DISPOSABLE-LOCAL-SQL` y `RF_AI_SQL_CONNECTION` configuradas fuera del historial con credenciales temporales. Solo acepta `127.0.0.1,14369`, catálogo `res`, y exige que esa base todavía no exista. Aplica las migraciones en la instancia descartable y prueba guardado, lectura, conservación Unicode, idempotencia, conflictos de versión y permanencia del informe tras ediciones. El contenedor y su credencial temporal se eliminan al terminar. El flujo CI compila este comprobador; su ejecución necesita una instancia SQL local descartable.
