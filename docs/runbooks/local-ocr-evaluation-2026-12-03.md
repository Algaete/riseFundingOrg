# OCR local de bases públicas — 03-12-2026

Se incorporó una ruta de evaluación local para los dos PDF que el parser nativo no podía leer adecuadamente. Usa Tesseract y Poppler dentro de un contenedor con red deshabilitada, raíz de solo lectura, fuentes montadas de solo lectura, 1 GiB de memoria y dos CPU. No está integrada al worker de Azure ni llama a un modelo de lenguaje o proveedor de pago.

## Resultado comprobado

Se procesaron e inspeccionaron visualmente las **22 páginas originales**. Se compararon los modos de segmentación 3, 6 y 11; se conservó el modo 3 como salida base y se registraron las correcciones en una capa separada.

| Documento | Páginas | Caracteres OCR | Caracteres revisados | Correcciones registradas | Comprobaciones críticas |
| --- | ---: | ---: | ---: | ---: | ---: |
| FONDAVE 2027 | 20 | 35.073 | 36.283 | 18 | 6 |
| Amphibian Ark Emergency | 2 | 3.450 | 3.450 | 1 | 6 |

Las correcciones abarcan, entre otros, un párrafo de financiamiento, certificados obligatorios, enlaces, campos de formularios, la columna de puntajes omitida y un signo `≤` leído como `<`. La página 14 de FONDAVE está casi vacía en el original: su baja cantidad de texto no era un fallo del lector.

**Esto no acredita OCR perfecto ni procesamiento automático listo para producción.** La revisión visual y las transcripciones fueron realizadas por el asistente; sigue pendiente la aprobación editorial humana. Persisten errores menores de ortografía y ruido de sellos. Los formularios no se convierten en formularios digitales rellenables. La confianza interna de Tesseract no se presenta como porcentaje de precisión.

Las dos páginas de Amphibian contienen una diferencia en la redacción del límite del presupuesto: la primera dice menos de una página y la segunda muestra `≤1`. Se conservan ambas expresiones de la fuente. Una futura extracción debe señalar la diferencia, no resolverla inventando una regla.

El resumen verificable, las huellas de entrada/salida y los límites están en `database/Evaluation/chile-ocr-evaluation-2026-12-03.results.json`. Los PDF, imágenes, TSV, revisiones y textos completos se guardan como artefactos locales, no en Git. La muestra sigue siendo de desarrollo; no es un conjunto reservado independiente.

## Reproducir la captura

Se requiere Docker. La imagen base está fijada por digest; las versiones exactas de los paquetes y el hash del modelo de idioma quedan dentro de cada captura. Los repositorios de paquetes pueden cambiar al reconstruir la imagen: registrar siempre el ID inmutable de la imagen local y revisar de nuevo si cambia el resultado. Los documentos están fijados por SHA-256 en el manifiesto del banco nativo del 02-12-2026.

```sh
docker build -t rf-ocr-evaluation:local tools/offline_ai/ocr
docker image inspect rf-ocr-evaluation:local --format '{{.Id}}'
# Usar el ID sha256:... anterior; no se aceptan etiquetas mutables.
python3 tools/offline_ai/run_ocr.py \
  --image "$RF_OCR_IMAGE_ID" \
  --source-directory "$RF_OCR_SOURCES" \
  --output-directory /tmp/rf-ocr-capture
```

`RF_OCR_SOURCES` debe contener `fondave.pdf` y `amphibian-emergency.pdf` de las URLs y hashes del manifiesto. Para comparar otra segmentación, añadir `--psm 6` o `--psm 11` y usar otra carpeta de salida. Nunca se reemplaza una captura previa.

Cada captura contiene el texto de todas las páginas, PNG originales renderizados, TSV, coordenadas y confianza por palabra, hashes, versión del motor, datos de idioma y parámetros. Hay límites de 10 MiB por PDF, 25 páginas, 3.500 píxeles por lado, 500.000 caracteres, 30.000 palabras y 8 MB para la evidencia JSON. Cada subproceso tiene tiempo máximo; el lanzador retira su propio contenedor incluso si vence el plazo global.

## Revisar y exportar

La revisión debe enumerar **cada página**, vincular su imagen y la captura mediante hashes, registrar quién la revisó y asignar `accept-for-evaluation` o `hold`. Debe incluir las seis comprobaciones críticas exigidas para cada documento, con citas y offsets de página. Las decisiones y citas del revisor son registros auditables; el validador no comprueba por sí solo que su interpretación sea correcta.

Una corrección conserva `start`, `before`, `after` y `reason`. Los offsets se miden en puntos de código Unicode del texto OCR original de esa página. El validador exige coincidencia exacta y rechaza solapamientos. La salida original permanece intacta; las tablas transcritas visualmente indican explícitamente cómo se representaron columnas y celdas vacías. No se completan importes ausentes.

```sh
python3 tools/offline_ai/ocr_review.py audit \
  --case-id fondave-2027-pdf \
  --capture-directory /tmp/rf-ocr-capture/fondave-2027-pdf \
  --review /tmp/fondave-review.json
python3 tools/offline_ai/ocr_review.py export-inputs \
  --case-id fondave-2027-pdf \
  --capture-directory /tmp/rf-ocr-capture/fondave-2027-pdf \
  --review /tmp/fondave-review.json > /tmp/fondave-model-inputs.json
python3 -m unittest discover -s tests/offline_ai -v
```

Una página retenida impide exportar el documento completo. Se verifica que el texto corresponda al TSV, que sus coordenadas estén dentro de la imagen y que no hayan cambiado imágenes, hashes o métricas. La exportación incluye texto revisado por página y declara las correcciones, pero excluye las respuestas/comprobaciones de referencia y sus razones. `editorialHumanReviewRequired` permanece en verdadero y `deploymentAuthorized` en falso. Una auditoría válida puede contener páginas retenidas: revisar `readyForModelEvaluation`.

## Pruebas y continuación

Se añadieron 13 pruebas de límites, integridad, aislamiento del comando, citas, correcciones, cobertura y bloqueo de exportación; el conjunto offline pasa 35 pruebas. CI ejecuta estos contratos con datos sintéticos y no descarga documentos ni ejecuta OCR. La comprobación con los PDF completos y su revisión visual se registraron localmente.

La siguiente etapa es evaluar extracción con un modelo de lenguaje sobre ANID y estos dos textos revisados, reservar nuevos documentos independientes y medir errores críticos, respaldo de citas, tokens, costo y latencia. Debe distinguirse el desempeño sobre OCR sin corregir del desempeño sobre transcripción revisada. Todavía no se han hecho llamadas de pago ni se ha activado IA en Azure; se mantiene el tope global de US$200 mensuales.

Referencias técnicas: [salidas TSV, idiomas y modos de Tesseract](https://tesseract-ocr.github.io/tessdoc/Command-Line-Usage.html) y [limitaciones de calidad y segmentación](https://tesseract-ocr.github.io/tessdoc/ImproveQuality.html).
