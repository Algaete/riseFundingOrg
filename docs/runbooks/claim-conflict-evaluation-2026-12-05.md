# Afirmaciones, contradicciones y documentos nuevos — 05-12-2026

La ronda anterior omitió una contradicción real entre una regla de presupuesto de menos de una página y otra que permitía una página completa. `conflict_evaluation.py` cambia el proceso: primero recoge afirmaciones con citas exactas y su ámbito; después combina sus valores localmente. El modelo ya no elige por sí solo una única conclusión y descarta la regla opuesta.

## Comportamiento

Cada documento se envía dos veces a `gpt-6-luna`, con razonamiento `low`, sin compartir las respuestas: una vez en orden de segmentos original y otra en orden inverso. Los identificadores, números de línea y caracteres originales permanecen iguales. Se usa el mismo modelo; no son revisores independientes. En documentos de un solo segmento las solicitudes son idénticas, por lo que no se promete un beneficio de posición en esos casos.

Cada afirmación incluye valor, ámbito (`requested`, `other` o `ambiguous`), explicación breve del ámbito y rangos de evidencia. El ámbito solicitado identifica la etapa/ciclo evaluados, sin incluir respuestas esperadas. La resolución de citas reutiliza el control de rangos de la ronda anterior. Las afirmaciones de otros ámbitos se conservan como evidencia de exclusión; no se convierten en valores del campo.

El programa combina ambas lecturas:

- Valores distintos para el mismo campo y ámbito: `conflict`, valor nulo.
- Ámbito ambiguo, campo inválido o evidencia presente en solo una lectura: `hold` para ese campo.
- Un valor coincidente respaldado por ambas lecturas: `known`, todavía pendiente de revisión editorial.
- Ausencia de afirmaciones aplicables en ambas lecturas: `unknown`.

La combinación distingue booleanos de números y conserva todos los pasajes resueltos. Un error en una fecha no descarta otros campos válidos; una acción o estructura global inválida sí retiene todos los campos. Las fechas conocidas deben ser fechas ISO de calendario válidas, no `unknown`, fechas imposibles ni cadenas de recurrencia. Monedas e idiomas exigen códigos del formato esperado; el formato no acredita que el código sea semánticamente correcto. Sigue dependiendo de que el modelo encuentre las afirmaciones y clasifique su ámbito correctamente. Dos omisiones iguales o dos citas semánticamente incorrectas pueden pasar el control de consistencia. No es una demostración general de detección de contradicciones.

## Muestra y referencias

El conjunto de desarrollo tiene dos variantes del documento de Amphibian Ark y doce casos sintéticos. Incluye límites estrictos/inclusivos, dos poblaciones con límites diferentes, sustitución expresa de una regla, monedas discrepantes, presupuesto agregado, montos históricos, información ausente e instrucciones maliciosas en documentos.

La muestra nueva contiene 15 documentos, uno por financiador: HABRI, Thrasher, GFCF, Hilton, TiME, Servicio Nacional del Patrimonio Cultural, Rufford, The Pollination Project, Awesome Disability, Rainforest Trust, Conservation Food & Health, Front Line Defenders, IDEA WILD, Open Technology Fund y Global Fund for Children. Son dos PDF completos y trece páginas HTML. Seis fuentes públicas ya estaban archivadas para el catálogo y nueve se descargaron para esta evaluación. No habían sido enviadas al modelo en los ensayos anteriores.

Las fuentes completas y textos extraídos están en `artifacts/conflict-evaluation-20261205/`, fuera de Git. El manifiesto versionado fija sus URLs, hashes, segmentos lógicos, ámbito y campos. Los PDF se extrajeron con PyMuPDF; se revisaron visualmente las páginas 2 y 5 de HABRI y 3, 6 y 18 de Patrimonio. El HTML se convirtió a texto con el parser estándar, sin ejecutar JavaScript; no equivale a una inspección visual del sitio web.

Las referencias se fijaron antes de todas las llamadas. El asistente revisó los pasajes y los casos de ausencia; falta revisión editorial humana independiente. Se evalúan `cashMax`, `currency`, `eligibleForChile` y `closeDate`. El máximo exige un tope rígido de dinero en el ámbito solicitado; montos orientativos, equipo en especie o presupuestos institucionales no lo sustituyen. Moneda no se infiere del país ni de `$` o `pesos`. Cierres recurrentes sin fecha completa no se convierten en un día ISO. Una lista externa de países o sanciones no consultada tampoco se rellena por intuición.

Los documentos nuevos tienen referencias auxiliares en `.expected.json` que nunca se envían al proveedor. La muestra tiene un único PDF chileno y predominio del inglés; no representa por sí sola todo el catálogo chileno ni acredita precisión general. Los casos sintéticos y de desarrollo se puntúan por separado.

## Gasto y ejecución

La ronda está limitada a **US$1**: 58 solicitudes con reserva conservadora de **US$0,73104850**. El plan vincula entradas, referencias, esquema, prompt, ámbito, orden, límites, modelo y tarifas. La implementación y sus dependencias evaluadoras quedan fijadas adicionalmente en `source-lock.json` antes de usar la clave.

Se reservan entradas al mayor costo de escritura de caché documentado, US$0,25 por millón, aunque no se pide retención extendida; salidas a US$0,50 por millón, incluyendo razonamiento. Para más de 272.000 tokens de entrada se aplican los multiplicadores de contexto largo. Son cotas conservadoras, no una factura ni un límite global de cuenta. Tarifas comprobadas en [precios oficiales](https://developers.openai.com/api/docs/pricing) y parámetros en [GPT-6 Luna](https://developers.openai.com/api/docs/models/gpt-6-luna).

Solo `run` usa red y exige credencial en memoria, huella exacta del plan y directorio nuevo. La reserva y cada intento se sincronizan a disco antes de enviar. No hay herramientas del modelo, proxies del entorno, redirecciones, almacenamiento del proveedor ni reintentos automáticos. Se conserva la reserva si falla transporte/protocolo y se detiene el resto; un error de contenido queda registrado para la evaluación. Las claves nunca se registran. Los comandos `plan` y `score` y las pruebas de CI son locales.

```sh
python3 -m unittest discover -s tests/offline_ai -v
python3 tools/offline_ai/conflict_evaluation.py plan \
  --bundle artifacts/conflict-evaluation-20261205/inputs.json \
  --references database/Evaluation/chile-conflict-2026-12-05.expected.json
```

El plan ejecutado tiene huella `7fc617670ba48474b9a9ca10cebe5c32f32890c111eb3e74a91922f2ce0d2cb1`. Repetirlo implicaría otro consumo; no es una reanudación. Pasaron 75 pruebas locales antes de las llamadas y 78 tras el ajuste local descrito a continuación. Cubren combinación de conflictos, ámbitos, evidencia parcial, integridad del texto, tipos, presupuestos, protocolo, reserva previa y ausencia de reintentos. Este cambio solo afecta evaluación fuera de producción: no activa IA, publicación automática, robots programados ni cobros en Azure.

## Resultados y ajuste local posterior

Las **58 llamadas terminaron sin reintentos**, con consumo superior estimado de **US$0,06227825** según los tokens reportados y las tarifas conservadoras anteriores. No se consultó factura ni saldo. El modelo detectó el conflicto real de Amphibian con el OCR revisado y conservó ambos pasajes. El OCR original sigue perdiendo el signo inclusivo: el valor `false` coincide con ese texto, pero no recupera por sí solo la contradicción del PDF.

| Resultado frente a referencias congeladas | Desarrollo | Documentos nuevos |
| --- | ---: | ---: |
| Primera puntuación de las llamadas: campos coincidentes | 37/40 | 42/60 |
| Primera puntuación: documentos completos coincidentes | 12/14 | 5/15 |
| Revalidación local final: campos coincidentes | 38/40 | 47/60 |
| Revalidación local final: documentos completos coincidentes | 12/14 | 4/15 |

La primera puntuación detectó que el modelo devolvía `"unknown"` como valor de fecha conocida. Se corrigió la validación literal y se aplicaron los errores por campo para conservar información válida del mismo documento. **No se repitió ninguna llamada, no se cambiaron las referencias y no se corrigieron las respuestas originales.** La puntuación inicial y el código previo se conservaron; `revalidate` aplica el validador final a las mismas respuestas guardadas.

La revalidación exige que el plan original sea íntegro y que entradas, referencias, prompt, esquema y todas las solicitudes sean idénticos; solo permite cambiar la política local de validación. No carga credenciales ni llama al proveedor. El plan final de validación tiene huella `e924af3f36aa9966b2519adf5f9b598f6918ab1d5e20d59dbb70e6ec0d7ece29` y queda vinculado al plan original. Al haber usado los hallazgos para ajustar el validador, esta muestra ya no puede tratarse como una validación independiente final de esa versión.

```sh
python3 tools/offline_ai/conflict_evaluation.py revalidate \
  --bundle artifacts/conflict-evaluation-20261205/inputs.json \
  --references database/Evaluation/chile-conflict-2026-12-05.expected.json \
  --output artifacts/conflict-evaluation-20261205/attempt-01
```

En los documentos nuevos persisten 13 discrepancias frente a referencia: nueve campos retenidos, tres ausencias de información que sí existe y un falso conflicto de monto en IDEA WILD, donde se mezclaron equipo y dinero. Las retenciones no cuentan como aciertos. Hay citas superpuestas, desacuerdos al interpretar cobertura geográfica y confusión entre moneda y tipo de aporte. El control literal evita que una cadena como `unknown` se presente como fecha, pero no resuelve estas cuestiones semánticas.

El asistente revisó las citas finales de los 100 campos evaluados. Esa inspección no sustituye una revisión humana independiente ni acredita precisión general. El próximo ensayo debe usar referencias revisadas por otra persona y documentos nuevos, con mayor cobertura chilena en español; también debe comprobar ámbitos y citas sin solapamientos. La activación en producción y la publicación automática siguen sin estar aprobadas por estos resultados.
