# Ensayo acotado de extracción con un proveedor — 03-12-2026

Estado: **preparado, sin llamadas reales al modelo**. El usuario confirmó que todavía no tiene configurado un proyecto de OpenAI API con facturación. Azure tiene `OpenAI__Enabled=false` y no se encontraron referencias a secretos OpenAI en la configuración de la API; tampoco una clave en las configuraciones locales consultadas. No se leyeron valores de secretos de Azure.

## Qué se evaluará

Cinco solicitudes independientes con tres PDF públicos completos: ANID (93 páginas nativas), FONDAVE (20 páginas, OCR original y revisado) y Amphibian Ark (2 páginas, OCR original y revisado). Los mismos documentos ya se usaron al desarrollar el evaluador: **no son un conjunto reservado independiente**. Sus capturas, hashes y decisiones visuales proceden de las [evaluaciones nativa](full-document-evaluation-2026-12-02.md) y [OCR](local-ocr-evaluation-2026-12-03.md).

Son 32 observaciones de campos críticos: 6 de ANID, 12 de FONDAVE y 14 de Amphibian. Las respuestas esperadas viven en `database/Evaluation/chile-document-model-2026-12-03.expected.json`, separadas de las solicitudes. No se envían al proveedor. Los segmentos nativos conservan todos los caracteres; sus identificadores no se presentan como páginas. Los segmentos OCR sí corresponden a páginas físicas.

El contrato distingue `known`, `unknown` y `conflict`. Por ejemplo, Amphibian no publica un tope monetario y sus dos páginas usan límites distintos para permitir una página completa de presupuesto. El OCR original pierde el símbolo inclusivo de la segunda página. Ambos textos se comparan con la referencia visual del PDF: un fallo con OCR original puede proceder del OCR y no necesariamente del modelo. Las diferencias deben analizarse por campo, sin atribuir toda la pérdida al modelo.

Cada afirmación conocida exige una cita literal única en un segmento; los conflictos exigen al menos dos citas y valor nulo. Las posiciones se calculan localmente en caracteres Unicode. Encontrar una cita literal **no demuestra que sostenga el valor**: el informe conserva `citationEntailmentReviewed=false`, `deploymentAuthorized=false` y revisión editorial pendiente. Tampoco hay respuestas generadas que autoricen publicar un fondo.

## Modelo y reserva de gasto

Se fija `gpt-4.1-mini-2025-04-14` como primera línea base económica, compatible con el contexto completo y salida estructurada. No se presenta como el modelo más reciente ni como una selección final por calidad. La [ficha oficial del modelo](https://developers.openai.com/api/docs/models/gpt-4.1-mini) confirma el snapshot, la ventana de 1.047.576 tokens y compatibilidad con Responses/Structured Outputs. Las [tarifas estándar consultadas el 03-12-2026](https://developers.openai.com/api/docs/pricing) son US$0,40/millón de tokens de entrada y US$1,60/millón de salida.

| Solicitud | Reserva conservadora en USD |
| --- | ---: |
| ANID nativo | 0,1199024 |
| FONDAVE OCR original | 0,0308348 |
| FONDAVE OCR revisado | 0,0313044 |
| Amphibian OCR original | 0,0168624 |
| Amphibian OCR revisado | 0,0168672 |
| **Total reservado** | **0,2157712** |

El límite de reserva del programa es **US$0,25 por ejecución**. Antes de llamar reserva un token por byte del cuerpo serializado más 16.384 tokens de margen de protocolo, y hasta 4.096 tokens de salida por solicitud. Esta es una estimación conservadora; no un límite duro de facturación del proveedor. El costo observado se calcula con `usage`, sin descontar caché. No cubre impuestos, cambios de tarifas, otras herramientas ni nuevas ejecuciones. Revisar las tarifas antes de ejecutar; el presupuesto total del proyecto continúa en US$200/mes.

La API se llama únicamente en el origen oficial fijo, con `store:false`, `service_tier:default`, sin herramientas ni navegación. Las [reglas de datos oficiales](https://developers.openai.com/api/docs/guides/your-data) aclaran que desactivar almacenamiento de Responses no equivale a Zero Data Retention: los registros de abuso pueden conservarse. Solo se enviarán estos documentos públicos; no perfiles, postulaciones ni datos de organizaciones usuarias. Este ensayo no habilita la integración de producción ni modifica sus requisitos de gobernanza.

## Preparación local reproducible

Los artefactos grandes están ignorados por Git. Desde la copia del repositorio que contiene las capturas anteriores:

```sh
mkdir -p artifacts/model-evaluation-20261203
python3 tools/offline_ai/model_evaluation.py prepare \
  --observations artifacts/document-evaluation-20261202/observations.json \
  --ocr-root artifacts/ocr-evaluation-20261203 \
  --bundle artifacts/model-evaluation-20261203/inputs.json
python3 tools/offline_ai/model_evaluation.py plan \
  --bundle artifacts/model-evaluation-20261203/inputs.json
python3 -m unittest discover -s tests/offline_ai -v
```

`prepare` vuelve a verificar las capturas OCR y la revisión visual de las 22 páginas; exige los hashes de los cinco textos congelados. Un documento cambiado necesita una nueva versión del banco. No consulta claves ni redes. Ni el bundle ni los archivos de evidencia se sobrescriben.

## Configurar la cuenta y ejecutar después

Seguir el [inicio oficial de la API](https://developers.openai.com/api/docs/quickstart): disponer de un proyecto con facturación y crear una clave de API en ese proyecto. La disponibilidad del modelo, el crédito y los límites de la cuenta aún no se han verificado. La clave se entrega al proceso como `OPENAI_API_KEY`; `OPENAI_PROJECT_ID` es opcional. No pegar claves en el chat, en comandos guardados en historial, en documentación ni en Git. Cargarla mediante el gestor de secretos o una entrada oculta en la terminal del usuario.

Después de revisar este ensayo y configurar la cuenta, ejecutar en esa misma sesión segura:

```sh
python3 tools/offline_ai/model_evaluation.py run \
  --bundle artifacts/model-evaluation-20261203/inputs.json \
  --approved-plan-sha256 cad1158e868d6719bec22f7f494919a720bfebb69eba126893e699ed29adf58a \
  --output artifacts/model-evaluation-20261203/live-attempt-01
python3 tools/offline_ai/model_evaluation.py score \
  --bundle artifacts/model-evaluation-20261203/inputs.json \
  --output artifacts/model-evaluation-20261203/live-attempt-01
```

La huella vincula textos, esquema, prompt, modelo, parámetros y reserva. No reemplaza la decisión del usuario sobre contratar/configurar servicios. El directorio debe ser nuevo: se escribe y sincroniza la reserva antes de enviar y cada intento queda registrado. Un timeout mantiene la reserva, detiene el resto y no se reintenta. Un directorio usado no puede reanudarse. Crear otro directorio constituye otra ejecución y otro gasto; el programa no impone un límite global de cuenta.

Se rechazan redirecciones, proxies del entorno, respuestas mayores de 1 MB, herramientas, rechazos del modelo, modelo/tier inesperado, JSON ambiguo, uso inconsistente y respuestas incompletas. Un resultado de extracción con citas o contrato inválidos conserva el uso observado y cuenta como error en todos sus campos; no impide comparar el resto de los documentos si la respuesta del proveedor fue válida. Un error de transporte o protocolo sí detiene el ensayo. No se registran claves, cabeceras ni cuerpos de error del proveedor.

El resultado guarda respuestas originales, posiciones de citas, uso, estimación de costo y latencia. `score` relee y valida esas respuestas; los archivos locales no constituyen una atestación independiente de autenticidad. Las pruebas unitarias usan respuestas sintéticas y jamás acreditan precisión de un proveedor real.

## Validación y pendientes

Pasaron 49 pruebas locales: las 35 anteriores y 14 nuevas. Incluyen mutaciones de texto y hashes, separación de referencias, tipos, citas inventadas/ambiguas, conflictos, coste, reserva durable antes de envío, ausencia de reintentos, rechazo de replay y control de respuestas del proveedor. CI ejecuta solo estos tests sin red; no invoca `run`.

Pendientes: configurar proyecto/clave, efectuar el ensayo real, revisar semánticamente cada cita y error, medir uso/costo/latencia reales, añadir un conjunto independiente y obtener revisión editorial humana. El despliegue de IA en Azure y la publicación automática permanecen fuera de esta entrega. No hubo cambios de runtime que requieran pruebas visuales de la página.
