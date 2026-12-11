# Evaluación offline de extracción — plataforma mundial, piloto Chile

La [consulta geográfica por país](../../docs/runbooks/global-geography-evaluation-2026-12-06.md) distingue el registro de la organización del territorio del proyecto, sin país predeterminado. Reutiliza el catálogo mundial de 249 países/territorios y conserva listas externas y reglas regionales para revisión. Los bancos históricos de Chile siguen siendo reproducibles; no representan un límite geográfico del producto.

La [extracción editorial con evidencia por dimensión](../../docs/runbooks/geography-evidence-2026-12-07.md) añade una comprobación conservadora del sujeto de la regla en las citas. Una afirmación sobre proyectos globales no basta para admitir entidades registradas en cualquier país. Las nuevas extracciones usan el protocolo v2; las evaluaciones y rondas anteriores se reproducen con sus políticas e implementaciones originales.

El [conector de captura HTML y revisión editorial](../../docs/runbooks/editorial-source-capture-2026-12-11.md) parte de una URL pública seleccionada por el operador, respeta robots, archiva HTML y texto y prepara el presupuesto de extracción. `editorial_source.py capture` descarga la fuente sin llamar a OpenAI; `verify` es local; `run` requiere la huella del flujo y genera el informe para el administrador. Una recaptura idéntica a una ejecución completada reutiliza su informe con cero llamadas de IA.

Para la prueba posterior con **tres PDF completos (115 páginas)**, el parser real y citas ligadas al texto extraído, consultar [la evaluación de documentos completos](../../docs/runbooks/full-document-evaluation-2026-12-02.md). Esa prueba detecta documentos que necesitan OCR; tampoco ejecuta un modelo ni acredita su precisión.

La siguiente etapa añade [OCR local y revisión visual de los dos PDF escaneados](../../docs/runbooks/local-ocr-evaluation-2026-12-03.md): 22 páginas, correcciones explícitas y exportación bloqueada si quedan páginas retenidas. Las capturas originales se conservan y no se confunde la confianza del OCR con precisión comprobada.

El [ensayo acotado con proveedor](../../docs/runbooks/bounded-model-evaluation-2026-12-03.md) se ejecutó el 05-12-2026: cinco consultas y 32 comprobaciones críticas, con consumo estimado de US$0,0364952. La conexión funcionó; ninguna extracción completa pasó las citas literales. La clave ya está configurada localmente y nunca se guarda en los informes. El banco original se conserva para reproducir ese resultado.

La [comparación con evidencia por líneas](../../docs/runbooks/source-line-evaluation-2026-12-05.md) añade `evidence_evaluation.py`: cinco entradas públicas para ambos modelos y ocho casos sintéticos para GPT-6 Luna, bajo reserva total de US$1 por ronda. El texto citado lo resuelve el programa desde rangos del original. `prepare`, `plan` y `score` son locales; **solo el comando explícito `run` accede a OpenAI**, con credencial y huella del plan revisado. CI solo ejecuta pruebas sintéticas. Los resultados no habilitan IA en Azure ni publicación automática.

La [evaluación de contradicciones y documentos nuevos](../../docs/runbooks/claim-conflict-evaluation-2026-12-05.md) incorpora `conflict_evaluation.py`. Recoge afirmaciones con su ámbito, realiza dos lecturas sin compartir respuestas y combina los valores localmente. Los desacuerdos o ámbitos ambiguos quedan retenidos para revisión. La ronda tiene 14 casos de desarrollo y 15 documentos nuevos de financiadores distintos, con fuentes y referencias congeladas antes de llamar al modelo. Conserva intactos los bancos y resultados anteriores.

La [mejora de interpretación del apoyo](../../docs/runbooks/support-scope-evaluation-2026-12-06.md) añade la política optativa `support-scope-v1`: separa dinero, equipamiento y montos orientativos; conserva condiciones geográficas y retiene listas externas sin verificar. Normaliza citas superpuestas sin descartar contradicciones. Incluye una revalidación local y un ensayo acotado con fuentes nuevas, sin activar IA pública.

La [evaluación con citas por identificador](../../docs/runbooks/evidence-block-evaluation-2026-12-06.md) añade `evidence-ids-v1`: el modelo elige fragmentos permitidos por el esquema y el programa recupera su texto y posiciones originales. Incluye verificación léxica de moneda y reglas para montos fijos e intervalos obligatorios. Conserva la política previa y mantiene la revisión editorial.

La [validación de fechas completas](../../docs/runbooks/deadline-evidence-evaluation-2026-12-06.md) añade `explicit-calendar-v1`: restringe fechas conocidas en el esquema y exige día, mes y año reconocibles en las citas contiguas. Mantiene la revisión de ámbito, las retenciones y los conflictos. La prueba con API es dirigida a regresiones, sin una nueva afirmación de precisión general.

Este primer banco comprueba el contrato de resultados y errores editoriales críticos sobre **15 notas resumidas y revisadas**, fechadas al 02-12-2026. No es un extractor de páginas/PDF, no prueba OCR ni la calidad de un modelo real. Las fuentes y descartes están en `database/Curation/chile-catalog-research-2026-12-02.json`.

El programa `evaluate.py` solo lee archivos locales. No consulta redes, proveedores, credenciales, perfiles de ONG ni SQL, y no publica fichas. La IA y el matching semántico continúan desactivados. Está separado de las evaluaciones de ranking semántico existentes: mide extracción editorial, no Recall@10 ni calidad de recomendaciones.

## Ejecución

```sh
python3 tools/offline_ai/evaluate.py validate
python3 -m unittest discover -s tests/offline_ai -v
python3 tools/offline_ai/evaluate.py export-inputs > /tmp/chile-extraction-inputs.json
python3 tools/offline_ai/evaluate.py score --predictions /tmp/predictions.json
```

`export-inputs` entrega las notas, fuentes, fecha de evaluación y nombres de campos solicitados, sin respuestas esperadas. No enviar el archivo `.expected.json` al modelo que se evalúe. El caso de inyección es ficticio y está marcado como tal; los otros son notas editoriales, no transcripciones literales ni contenido completo de las fuentes.

Una futura ejecución autorizada debe producir este formato para **todos** los casos, con exactamente los campos solicitados en cada uno:

```json
{
  "datasetVersion": "chile-extraction-2026-12-02-v1",
  "cases": [
    {
      "id": "waitt-geography",
      "fields": {"eligibleForChile": false, "recommendedAction": "discard"},
      "sourceUrls": ["https://www.waittfoundation.org/roc-grants"]
    }
  ]
}
```

El ejemplo es parcial y será rechazado por cobertura incompleta. `null` significa desconocido, no falso. `eligibleForChile=true` indica que el país está admitido; no garantiza elegibilidad de cualquier ONG o proyecto. `deadlineUtc` usa ISO sin sufijo y representa UTC, igual que el catálogo. `cashMin`/`cashMax` son límites monetarios por premio/proyecto, nunca presupuesto agregado, producto en especie ni monto habitual. Un límite distinto por modalidad debe conservarse en la revisión manual.

Las acciones permitidas son `review` (enviar a revisión humana), `discard` y `hold` (evidencia insuficiente). No existe `publish`. Se rechazan casos faltantes o duplicados, campos adicionales, tipos incorrectos, URLs inventadas, JSON ambiguo y entradas mayores de 2 MB. Referenciar una URL permitida **no demuestra que respalde la afirmación**: la comprobación de citas requiere revisión adicional.

## Interpretación de resultados

Todos los campos de esta primera muestra son críticos. Basta un cierre falso, una elegibilidad geográfica inventada, una hora no publicada o un monto inflado para fallar. Código de salida: `0` pasa, `1` hay errores de contenido, `2` contrato inválido. `offlineFixturePass` describe únicamente los archivos proporcionados; nunca autoriza despliegue. `liveModelEvaluated=false` indica que esta herramienta no ejecutó ni verificó un proveedor.

Las pruebas con respuestas de referencia y mutaciones validan el **evaluador**, no una IA. Antes de habilitar un piloto real falta acordar su caso de uso, usar documentos completos con un conjunto reservado independiente, guardar modelo/versión/configuración/costo/latencia y revisar citas y restricciones con personas. Mantener el gasto total dentro de US$200/mes y la aprobación editorial humana. No redactar postulaciones para fuentes que prohíban contenido generado por IA.
