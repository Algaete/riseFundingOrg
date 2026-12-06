# Citas por identificador y montos fijos — 06-12-2026

El PR #49 quedó integrado en `main` como `d21f70f2d7fad8b121cd67e33567739f58bf46fb`, con los tres controles aprobados y el árbol idéntico al probado. La siguiente mejora aborda rangos de líneas invertidos o demasiado largos, inferencias de moneda a partir de `$` y confusión entre montos fijos y orientativos.

## Contrato de evidencia

Los casos con `citationPolicy: evidence-ids-v1` y `evidencePolicy: support-scope-v1` reciben bloques de hasta 800 caracteres con identificadores calculados localmente. El esquema de salida permite únicamente los IDs de ese documento mediante una definición compartida. El modelo no escribe posiciones ni transcribe citas: el programa resuelve el ID al texto original, segmento, offsets y hash.

Los bloques conservan todos los caracteres y su orden, incluidos Unicode y espacios. Se prefieren cortes entre líneas o palabras; una regla puede continuar en el bloque siguiente y el prompt exige conservar ese contexto. El orden inverso solo cambia el orden de segmentos, nunca IDs ni texto. Se admiten hasta ocho fragmentos por afirmación y 700 por documento; se rechazan IDs ajenos, repetidos, cambios de fuente y catálogos excesivos antes de enviar una solicitud. Los fragmentos en blanco se conservan en la entrada, pero no son seleccionables como citas.

Esta restricción evita coordenadas inventadas y rangos invertidos. No demuestra que el fragmento elegido sustente el valor: el modelo todavía puede citar un pasaje equivocado o ignorar una excepción. Las afirmaciones distintas y sus contradicciones se conservan para revisión editorial. Se mantienen dos lecturas del mismo modelo; en fuentes de un segmento ambas solicitudes son iguales y no constituyen revisión independiente.

La política anterior sigue disponible sin cambios en sus solicitudes. La revalidación local reproduce exactamente los 68 resultados de los 17 casos de la ronda anterior, sin red ni nuevas llamadas. El nuevo contrato es optativo y no modifica la aplicación web ni activa funciones públicas de IA.

## Interpretación del apoyo

El prompt distingue un monto fijo de financiación, un intervalo obligatorio y un rango habitual. El monto único por proyecto y el extremo superior de un intervalo obligatorio pueden delimitar el apoyo. Los promedios, preferencias y montos típicos no se convierten en máximos rígidos. Una transferencia para comprar equipo sigue siendo dinero del proyecto; la entrega directa de equipo es apoyo en especie.

Las monedas solicitadas exigen denominación literal en sus citas: código completo o equivalencia explícita para USD, CLP, EUR o GBP. `$` o `pesos` solos no bastan. Las denominaciones no reconocidas quedan retenidas. Este control léxico no determina por sí solo si la moneda pertenece al apoyo solicitado; la clasificación de ámbito y la revisión editorial siguen siendo necesarias. Los montos conservan el control numérico literal anterior, con sus limitaciones para cifras escritas solo en palabras o formatos no reconocidos.

## Prueba acotada

Pasaron **99 pruebas locales** antes de usar la API. Cubren cobertura íntegra de caracteres y offsets, Unicode, líneas HTML largas, estabilidad de IDs, referencias fuera de fuente, duplicados, tamaño máximo, contradicciones entre bloques, tipado, moneda inferida, aislamiento de errores por campo y límites de costo/transporte. CI solo ejecuta pruebas locales con respuestas simuladas, sin claves ni consumo de API.

Se congelaron 17 casos anteriores como desarrollo —13 documentos y cuatro sintéticos— y dos fuentes nuevas: Comunidades en Acción 2026 de HGT Iquique y la página de SEED Grant de International Trans Fund. La primera está en español y corresponde a un programa chileno; la segunda distingue dos tipos de subvención de un requisito de presupuesto institucional. Se archivaron las páginas completas y sus hashes. Los valores se contrastan contra esas capturas; no se afirma que todas las convocatorias estén abiertas hoy.

Las referencias fueron preparadas por el asistente antes de las llamadas. No son una validación humana independiente. Los documentos anteriores ya se usaron para mejorar el sistema; los dos nuevos son una muestra pequeña y no acreditan precisión general. No se enviaron formularios ni datos de organizaciones.

El plan `c68be9245edd7cdd8f86f06f7a5c3a4dce1341819057734c14a544001d5b81a5` fija **38 consultas**, con reserva conservadora de **US$0,55481950** dentro del tope de **US$1**. Modelo `gpt-6-luna`, razonamiento `low`, salida máxima de 8.192 tokens, sin herramientas ni reintentos. Las solicitudes usan `store=false`; esto no equivale a una garantía de ausencia de registros internos del proveedor. La clave se carga únicamente en memoria.

El esquema usa las definiciones compartidas, enumeraciones y límites de arrays admitidos por la [documentación de Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs). Se mantienen las tarifas conservadoras verificadas el 06-12-2026 en [precios oficiales](https://developers.openai.com/api/docs/pricing): US$0,25/millón de entrada y US$0,50/millón de salida, con los multiplicadores documentados de contexto largo.

Las respuestas, fuentes, plan y código congelado se guardan en `artifacts/evidence-blocks-20261206/`, fuera de Git. El manifiesto y las referencias están versionados.

```sh
python3 -m unittest discover -s tests/offline_ai -v
python3 tools/offline_ai/conflict_evaluation.py plan \
  --bundle artifacts/evidence-blocks-20261206/inputs.json \
  --references database/Evaluation/chile-evidence-blocks-2026-12-06.expected.json
```

## Resultado

Las **38 consultas terminaron sin reintentos**, con consumo superior estimado de **US$0,06010150**. No se consultó factura ni saldo. No se cambiaron código, prompt ni referencias después de observar las respuestas.

Las 121 afirmaciones devueltas en las 38 respuestas usaron identificadores válidos de sus documentos; no hubo errores de coordenadas, rangos invertidos ni referencias inexistentes. Es una comprobación estructural de citas, no una certificación de respaldo semántico.

| Muestra | Campos coincidentes | Documentos completos |
| --- | ---: | ---: |
| 17 casos anteriores usados para desarrollo | 62/68 | 13/17 |
| Dos documentos nuevos | 6/8 | 0/2 |

La ronda anterior tenía 57/68 coincidencias en esos mismos 17 casos. Se recuperaron siete campos: cierre de Thrasher, geografía de TiME, Patrimonio y Reporters Respond, y montos de Open Technology Fund, Descúbreme y FPA. Aparecieron dos retenciones adicionales en Rainforest Trust: moneda inferida sin denominación explícita y una fecha que el modelo devolvió como `unknown` en vez de dejar sin afirmaciones. La mejora neta es de cinco campos; no se ocultan esas regresiones.

Quedan ocho discrepancias, todas retenidas: tres en Rainforest Trust (moneda, cobertura y fecha), moneda de Conservation Food & Health, cobertura de Open Technology Fund y Actiefonds, geografía de HGT y monto de SEED. El control de moneda bloqueó dos inferencias de USD sin evidencia explícita. La exclusión geográfica por listas externas sigue pendiente de consulta editorial. El intervalo SEED continúa recibiendo clasificaciones distintas en las dos lecturas; no se elige automáticamente la más permisiva.

Ningún valor final conocido contradice las referencias congeladas, pero las referencias son del asistente y esta muestra es pequeña. Se revisaron los resultados y los pasajes de los campos recuperados y de las fuentes nuevas; no existe revisión humana independiente de todas las citas. Las condiciones guardadas tampoco son una lista exhaustiva de requisitos de postulación.

El siguiente paso es aplicar un formato estricto a fechas conocidas, mejorar la interpretación uniforme de intervalos obligatorios y revisar las reglas geográficas con las fuentes complementarias. Antes de publicar fichas sigue siendo necesaria la revisión editorial. La mejora no habilita IA pública, robots programados, publicación automática ni despliegues en Azure.
