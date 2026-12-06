# Comparación de extracción con evidencia por líneas — 05-12-2026

La primera ejecución real de `model_evaluation.py` completó cinco solicitudes por US$0,0364952 estimados, pero ninguna extracción completa pasó las citas literales. Hubo alteraciones de texto, identificadores de segmento incorrectos, confusión entre aporte de asociadas y subsidio recibido por otras beneficiarias, y una contradicción no detectada. La clave ya está configurada: el pendiente es calidad y evaluación independiente.

## Cambio y alcance

`evidence_evaluation.py` conserva todos los caracteres de los cinco textos congelados y numera sus líneas dentro de cada segmento. La respuesta selecciona `segmentId`, `startLine` y `endLine`; el programa obtiene la cita exacta y sus posiciones Unicode del original. No normaliza, corrige ni inventa el texto citado. Rechaza rangos inexistentes, solapados, duplicados o mayores de 1.200 caracteres. Una cita que existe todavía puede no sostener el valor: la revisión semántica sigue siendo obligatoria.

Se comparan `gpt-4.1-mini-2025-04-14` y `gpt-6-luna` sobre las mismas cinco entradas públicas (tres documentos, incluyendo OCR original y revisado). El segundo utiliza `reasoning.effort=low`; es una comparación de configuraciones, no un experimento que aísle una sola variable. El modelo anterior sigue únicamente como referencia y tiene retiro anunciado para el 14-01-2027. La documentación del candidato expone `gpt-6-luna` sin snapshot fechado: no se promete reproducibilidad inmutable de sus pesos.

Ocho casos sintéticos adicionales prueban reparto de subsidio frente a cofinanciamiento, presupuesto agregado, límites contradictorios, información ausente, instrucciones maliciosas en documentos, moneda ambigua, fechas ambiguas, exclusión territorial y montos históricos. Están rotulados como ficticios y nunca son convocatorias publicables. No son documentos independientes reservados.

## Referencias fijadas antes de las llamadas

El banco anterior permanece intacto. La nueva referencia `chile-evidence-2026-12-05.expected.json` registra dos decisiones detectadas en la revisión anterior:

- ANID solo expresa pesos, sin código ISO ni denominación inequívoca en el texto congelado. La política ya prohibía inferir moneda a partir del país; la nueva expectativa es `unknown`. No se cambió después de ver las respuestas nuevas.
- Amphibian con OCR original perdió el signo inclusivo. La referencia del **texto recibido** es `false`; la del **PDF revisado** sigue siendo `conflict`. Se reportan ambas para no atribuir al modelo toda pérdida del OCR.

La huella del plan vincula entradas, prompt, esquema, modelos, parámetros, tarifas y el hash de las referencias. Las respuestas esperadas jamás se envían al proveedor. Las fuentes y estas referencias fueron revisadas por el asistente; falta revisión editorial humana independiente.

## Presupuesto y ejecución

El usuario autorizó una primera ronda con máximo de US$1. La reserva conservadora calculada para las 18 solicitudes fue **US$0,462766850**. GPT-6 Luna reserva toda entrada al máximo de escritura de caché (US$0,125/millón), aplica sobreprecio de contexto largo cuando la reserva supera 272.000 tokens y cuenta razonamiento dentro de los tokens de salida. No es un corte de facturación global de la cuenta: cubre esta ejecución del programa. Tarifas y retiro consultados el 05-12-2026 en [GPT-6 Luna](https://developers.openai.com/api/docs/models/gpt-6-luna), [GPT-4.1 mini](https://developers.openai.com/api/docs/models/gpt-4.1-mini) y [deprecaciones](https://developers.openai.com/api/docs/deprecations).

Solo se usa el origen fijo `https://api.openai.com/v1/responses`, con `store:false`, tier estándar, sin herramientas, proxies del entorno ni redirecciones. La reserva se sincroniza a disco antes de enviar; cada solicitud deja constancia antes del acceso externo. Un error de transporte/protocolo detiene el resto sin reintento, conservando la reserva. Un directorio utilizado no puede ejecutarse de nuevo. Los errores de contenido se conservan para puntuar la comparación. No se registran claves ni cuerpos de error del proveedor.

```sh
python3 tools/offline_ai/evidence_evaluation.py prepare \
  --source artifacts/model-evaluation-20261203/inputs.json \
  --bundle artifacts/evidence-evaluation-20261205/inputs.json
python3 tools/offline_ai/evidence_evaluation.py plan \
  --bundle artifacts/evidence-evaluation-20261205/inputs.json
python3 -m unittest discover -s tests/offline_ai -v
```

Para una nueva ejecución revisada, cargar `OPENAI_API_KEY` en el proceso desde el gestor de secretos o la variable local autorizada `FUNDSFORNGOS_API_KEY_OPENAI`, sin imprimirla ni copiarla al historial. El ejecutor de esta ronda la leyó selectivamente del `.env` ignorado por Git; nunca ejecutó ese archivo como un script. `run` exige `--approved-plan-sha256` y un `--output` nuevo. El plan ya ejecutado tiene huella `edd28a543dca21bf5ce5a5624dd637e06b8ddd18cd1033d61fb877d143a315a0`; repetirlo sería otra ronda y otro consumo, no una reanudación.

## Resultados reales de esta ronda

| Configuración y muestra | Campos iguales a referencia de entrada | Extracciones con rangos válidos | Extracciones que pasan ambos controles | Consumo estimado superior |
| --- | ---: | ---: | ---: | ---: |
| GPT-4.1 mini, cinco entradas públicas | 29/32 | 4/5 | 2/5 | US$0,0470928 |
| GPT-6 Luna, cinco entradas públicas | 31/32 | 5/5 | 4/5 | US$0,01482625 |
| GPT-6 Luna, ocho casos ficticios | 19/19 | 8/8 | 8/8 | US$0,001253 |

**Total: US$0,06317205** estimados según `usage`, incluyendo una cota superior de escritura de caché. No se consultó la factura ni el saldo: estos importes no acreditan un cargo efectivo en dinero. La ronda anterior permanece separada. Los aciertos frente a referencias de desarrollo no son una estimación de precisión general.

Persiste un fallo crítico: con OCR revisado, Luna responde que el presupuesto puede ocupar una página completa y cita la regla inclusiva de la página 2, pero omite la regla estricta de la página 1. La respuesta correcta del banco es conflicto. El control automático detecta la discrepancia porque aquí conocemos la referencia; no demuestra que el sistema detectaría cualquier conflicto en una convocatoria nueva.

Pasaron 61 pruebas locales (49 anteriores y 12 nuevas), incluidas integridad de texto y referencias, rangos/Unicode, límites de gasto, caché/contexto largo, protocolos, rechazo de herramientas, reserva antes de envío y ausencia de reintentos. Ninguna llamada de evaluación usa datos privados de ONG. Evidencia local completa: `artifacts/evidence-evaluation-20261205/`, fuera de Git.

## Pendientes

Resolver el tratamiento de contradicciones entre páginas, preparar 15–20 documentos independientes con referencias revisadas antes de evaluar, completar revisión editorial humana y luego probar el circuito administrativo completo. No hay autorización de despliegue derivada del resultado: IA en Azure, publicación automática, cobros y extracción programada conservan su estado anterior. La inspección visual de la web de Azure no forma parte de este cambio sin UI; sigue pendiente recuperar la herramienta de navegador.
