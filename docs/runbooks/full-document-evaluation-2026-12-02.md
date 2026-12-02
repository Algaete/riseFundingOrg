# Evaluación de PDF completos — 02-12-2026

La evaluación usa el mismo `SecurePdfTextExtractor` del worker, sin iniciar el host, consultar credenciales, conectarse a Azure, enviar documentos a un proveedor o publicar resultados. Es un paso previo a medir la IA. No modifica el catálogo ni habilita servicios de pago.

## Documentos y hallazgo

Los tres archivos públicos completos, sus URLs, páginas y SHA-256 están fijados en `database/Evaluation/chile-full-pdf-2026-12-02.inputs.json`. Se conservan como artefactos locales; no se distribuyen sus PDF ni su texto completo en Git. Si cambia un archivo, el evaluador se detiene hasta revisar y versionar nuevamente la muestra.

| Documento | Páginas | Lectura con el parser existente | Decisión de preevaluación |
| --- | ---: | --- | --- |
| FONDAVE Valdivia 2027 | 20 | Solo 19 separadores de página; ahora texto vacío y extracción con errores | Pendiente de OCR o transcripción revisada |
| ANID IDeA I+D 2027 | 93 | 246.104 caracteres; sin truncamiento | Texto disponible para evaluación, sujeto a revisión de citas |
| Amphibian Ark Emergency Grants | 2 | 39 caracteres, principalmente viñetas; apenas 2 y 1 caracteres alfanuméricos por página | Pendiente de OCR o transcripción revisada |

El error de FONDAVE estaba en contar los separadores agregados por el parser como contenido. Se corrige normalizando una salida enteramente en blanco a cadena vacía, conservando coherentes el hash, el conteo y el resultado `no-extractable-text`. Las pruebas de dos y veinte páginas reproducen el fallo anterior. El texto útil conserva su formato y contenido.

La versión de procesamiento cambia a `2-pdfpig-0.1.15`; la dependencia PdfPig permanece igual. Los trabajos durables creados con la versión 1 no deben mezclarse con workers de versión 2: el control existente rechaza esa combinación. Antes de desplegar o habilitar extracción, coordinar API y worker, revisar trabajos pendientes y crear nuevas solicitudes con la configuración vigente. Esta entrega no activa ni despliega esos servicios.

## Reproducir sin servicios externos

Usar el SDK fijado en `global.json` y Python 3.9 o superior. `SOURCES` representa una carpeta local con `fondave.pdf`, `anid.pdf` y `amphibian-emergency.pdf`, previamente descargados de las URLs del manifiesto. No sustituir silenciosamente un PDF actualizado.

```sh
dotnet build tools/FundingPlatform.DocumentEvaluation -c Release
python3 tools/offline_ai/full_documents.py validate
python3 tools/offline_ai/full_documents.py extract \
  --source-directory "$SOURCES" \
  --extractor tools/FundingPlatform.DocumentEvaluation/bin/Release/net10.0/FundingPlatform.DocumentEvaluation.dll \
  > /tmp/pdf-observations.json
python3 tools/offline_ai/full_documents.py preflight \
  --observations /tmp/pdf-observations.json
python3 tools/offline_ai/full_documents.py export-inputs \
  --observations /tmp/pdf-observations.json > /tmp/pdf-model-inputs.json
python3 -m unittest discover -s tests/offline_ai -v
```

Cada documento se lee con los límites de producción: 10 MiB, 250 páginas y 500.000 caracteres. Además se cuentan caracteres alfanuméricos por página con el mismo parser. Cualquier página con menos de 50, error o truncamiento impide exportar el documento al modelo. El umbral es conservador y puede retener portadas o páginas legítimamente vacías; requiere inspección visual, no significa automáticamente que sea necesario OCR. Tampoco detecta todos los casos de páginas mixtas con imágenes: superar el umbral no demuestra lectura íntegra de la información visual.

El paquete exportado contiene el texto completo extraído de ANID, las seis preguntas y las huellas del PDF y del texto. Las respuestas esperadas se guardan por separado y no se exportan. No abrevia documentos para hacerlos caber en un límite de tokens. Una futura ejecución debe comprobar capacidad y presupuesto antes de enviar el paquete. Los dos PDF retenidos no pueden recibir respuestas inferidas como si se hubieran leído.

## Contrato de predicciones y citas

`score --observations /tmp/pdf-observations.json --predictions /tmp/pdf-predictions.json` comprueba predicciones locales con el siguiente formato. El ejemplo es intencionalmente incompleto y no pasa el contrato:

```json
{
  "datasetVersion": "chile-full-pdf-2026-12-02-v1",
  "cases": [{
    "id": "anid-idea-2027-pdf",
    "action": "review",
    "fields": {"cashMax": 230000000},
    "evidence": {
      "cashMax": {"textSha256": "<hash del texto exportado>", "start": 0, "quote": "<cita literal>"}
    }
  }]
}
```

Los seis campos de ANID son críticos: tope inicial por proyecto en CLP (sin sumar suplementos posteriores), moneda, admisión de entidades chilenas, antigüedad mínima de instituciones privadas y los aportes mínimos de beneficiarias y entidades asociadas como porcentaje del **subsidio solicitado**. No describen toda la elegibilidad ni autorizan recomendar ANID a cualquier ONG.

Cada campo exige su cita literal de hasta 600 caracteres y un offset en puntos de código Unicode del texto exportado. Se rechazan citas inventadas, hashes/posiciones incorrectos, campos faltantes, documentos duplicados o retenidos y acciones de publicación. Una cita que existe puede no respaldar la respuesta: `citationTextMatches=true` **no** implica `citationEntailmentReviewed=true`. Esa revisión sigue siendo humana.

Los códigos de salida son 0 para una operación válida, 1 para errores críticos en las predicciones y 2 para entradas inválidas. Una preevaluación válida puede contener documentos retenidos: consultar `readiness`, no interpretar el código 0 como aprobación de todos los PDF.

## Alcance de la evidencia y siguiente paso

Las pruebas con respuestas de referencia validan el evaluador; no son resultados de un modelo. `liveModelEvaluated` y `deploymentAuthorized` permanecen en falso. La muestra de tres documentos es de desarrollo, no un conjunto reservado independiente; no permite estimar precisión general. CI compila el evaluador y prueba contratos/regresiones con datos sintéticos; no descarga estos PDF ni llama a un proveedor.

Para la siguiente etapa: resolver OCR y revisar sus salidas, reservar documentos adicionales, fijar modelo/versión/prompt, verificar límites de entrada y establecer un monto máximo para la ejecución. Después registrar tokens, costo real, latencia y errores por campo, y revisar si cada cita respalda la conclusión. El total mensual de infraestructura y servicios debe permanecer dentro de US$200. Las organizaciones reales y sus documentos privados quedan fuera de esta muestra pública.
