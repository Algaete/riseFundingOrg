# Dinero, equipamiento y cobertura geográfica — 06-12-2026

La ronda anterior confundió el valor de equipamiento con un máximo de dinero y descartó citas útiles por solaparse. Esta mejora conserva los pasajes originales y añade una clasificación explícita de la evidencia antes de combinar los valores. Solo cambia herramientas de evaluación editorial fuera de producción.

## Cambios de comportamiento

`conflict_evaluation.py` valida primero cada rango original y después une únicamente los rangos superpuestos de una misma afirmación y segmento. Conserva las citas originales junto al texto resuelto. No une afirmaciones diferentes, no cambia números de línea, no corrige rangos invertidos y no elimina contradicciones. Un rango inválido o una unión que supera 1.200 caracteres sigue reteniendo el campo.

Los casos con `evidencePolicy: support-scope-v1` usan el contrato de `support_policy.py`:

- `cashMax` distingue máximo obligatorio de efectivo, orientación, equipo, presupuesto institucional, total del programa, montos históricos y casos inciertos. Las categorías ajenas al efectivo se excluyen aunque el modelo marque su ámbito como solicitado. Para un máximo solicitado se exige además encontrar el número en sus citas; formatos no reconocidos quedan retenidos. La presencia literal de un número no demuestra su significado.
- `currency` admite la moneda explícita del apoyo aunque sea equipamiento o no exista un máximo de dinero. Excluye monedas de donaciones que recibe el financiador y requisitos ajenos al apoyo. No deduce moneda de `$`, `pesos` ni del país.
- `eligibleForChile` distingue inclusión, exclusión, regla geográfica externa pendiente y menciones incidentales. Una lista externa o sanciones sin verificar retiene el campo. Las condiciones citadas se guardan para el editor; la admisión geográfica nunca certifica una organización ni garantiza que todas las regiones sean admisibles.

Las categorías las propone el modelo: una clasificación semánticamente equivocada puede superar estos controles. La revisión editorial sigue siendo necesaria. Se conservan las dos lecturas con orden de segmentos invertido; siguen siendo el mismo modelo, y en fuentes de un solo segmento las solicitudes son idénticas. No se presentan como revisores independientes.

La política es optativa por caso. Los casos antiguos conservan su prompt y esquema; `revalidate` permite aplicar la normalización local a respuestas guardadas sin cambiar solicitudes ni referencias. Los hashes de las solicitudes fijan el prompt y el esquema de la nueva política, y el bloqueo de fuentes fija también su implementación.

## Revisión local sin API

La revalidación de las 58 respuestas de la ronda previa pasó de 85 a 88 campos coincidentes sobre 100: recuperó el conflicto sintético de montos y dos coberturas geográficas con citas superpuestas. No cambió referencias ni respuestas originales. El conjunto previo ya es desarrollo; este resultado no es validación independiente ni una medición de precisión general.

Pasaron 88 pruebas locales antes de las nuevas llamadas. Incluyen separación entre equipo y efectivo, importes agrupados, rechazo de números inventados o fragmentos decimales, monedas de equipamiento, condiciones geográficas, listas externas, contradicciones, integridad de citas, plan, presupuesto y transporte sin reintentos. CI las ejecuta sin credenciales ni llamadas pagadas.

## Muestra nueva y límite

La ronda tiene 34 llamadas a `gpt-6-luna` con razonamiento `low`: ocho documentos anteriores con fallos, cuatro regresiones sintéticas y cinco fuentes nuevas. Estas últimas son Descúbreme 2027, FPA Forjadores Ambientales 2027, Het Actiefonds (solicitud regular), International Fund for Fishing Safety y Reporters Respond en español. Dos corresponden a programas chilenos y tres están en español. El intento de archivar la página APC de Japón falló y se excluyó antes de la evaluación.

Se guardó el PDF completo de Descúbreme de 26 páginas; se enviaron sus 25 páginas con texto extraíble, conservando numeración original. La portada sin texto extraíble queda en el archivo original. Se inspeccionaron visualmente las páginas 3, 4 y 5, con población, fechas y montos. El HTML se convirtió a texto sin ejecutar JavaScript; no equivale a probar visualmente los sitios ni a resolver condiciones dinámicas de formularios. Las reglas se evalúan tal como aparecen en las capturas: no se declara que todas las convocatorias estén abiertas hoy.

Las fuentes, referencias y código se fijaron antes de las llamadas. El asistente preparó las referencias; falta revisión humana independiente. Los resultados nuevos se separan del desarrollo y las retenciones cuentan como discrepancias.

La reserva conservadora es **US$0,53686350**, dentro del tope de **US$1**. El plan `42354f4354feff7f4ec61bf78c1d2139ab215b5a89e32b883b814e7e4f014f2a` fija 34 solicitudes. Se comprobaron modelo y tarifas en la documentación oficial el 06-12-2026: [GPT-6 Luna](https://developers.openai.com/api/docs/models/gpt-6-luna) y [precios](https://developers.openai.com/api/docs/pricing). Se conserva la cota de US$0,25/millón de entrada y US$0,50/millón de salida, con multiplicadores de contexto largo; no es factura ni límite global de cuenta.

La clave solo se carga en memoria desde la variable autorizada. No hay herramientas del modelo, redirecciones, proxies del entorno, almacenamiento del proveedor ni reintentos automáticos. La reserva y cada intento se escriben antes de enviar. Los documentos y respuestas están en `artifacts/support-scope-20261206/`, fuera de Git; los manifiestos y referencias están versionados.

```sh
python3 -m unittest discover -s tests/offline_ai -v
python3 tools/offline_ai/conflict_evaluation.py plan \
  --bundle artifacts/support-scope-20261206/inputs.json \
  --references database/Evaluation/chile-support-scope-2026-12-06.expected.json
```

La IA pública, publicación de fondos y cambios de Azure no se activan mediante esta evaluación.

## Resultado y ajuste local final

Las 34 consultas terminaron, sin reintentos, con consumo superior estimado de **US$0,06404325**. No se consultó factura ni saldo. El archivo `score.json` conserva la primera puntuación: 40/48 campos de desarrollo y 16/20 nuevos.

La revisión encontró una limitación del evaluador: IDEA WILD enumeró nueve montos de equipo/orientativos, pero el contrato local anterior admitía ocho afirmaciones. Se amplió a 32 únicamente para los campos con categorías; se validan todas y nunca se trunca la lista. El contrato antiguo mantiene ocho. Las pruebas incluyen una contradicción al final de una lista de 32, evitando que el ajuste oculte un valor opuesto. Pasaron **90 pruebas** tras el cambio.

Se reaplicó el validador a las respuestas originales, sin nuevas consultas, cambios de prompt, referencias o solicitudes. `before-inventory-cap-fix/` conserva la implementación inicial; `score-final.json` vincula el plan original con el plan de validación final `b1ea0f20b6fe18037c42095ad5ba17bc8c23768c1d9016b18aab4f8b05543057`.

| Muestra | Campos coincidentes finales | Documentos completos |
| --- | ---: | ---: |
| Ocho documentos anteriores usados para desarrollo | 25/32 | 2/8 |
| Cuatro regresiones sintéticas | 16/16 | 4/4 |
| Cinco documentos nuevos | 16/20 | 1/5 |

En los ocho documentos anteriores, la versión previa tenía 22/32 coincidencias. Ahora IDEA WILD queda sin un máximo conocido de efectivo, conserva USD como moneda del equipo y ya no presenta el falso conflicto entre equipo y dinero. También se recupera USD en TiME. Esto muestra mejoras concretas en estos ejemplos, no una garantía general. Hay regresiones puntuales: un cierre antes extraído se retiene por un rango invertido y el modelo discrepa sobre el máximo de Open Technology Fund.

Persisten **11 discrepancias**: diez retenciones y una omisión geográfica de Rainforest Trust. Entre las retenciones hay rangos invertidos, citas demasiado largas y desacuerdos sobre si un importe fijo o intervalo constituye un máximo obligatorio. Los cuatro campos nuevos discrepantes son los montos de Descúbreme y FPA, y la geografía de Actiefonds y Reporters Respond. No se cuenta una retención como acierto. Una lectura de Conservation Food & Health infirió USD a partir de `$`; el desacuerdo entre lecturas impidió aceptarlo como valor conocido, pero esa inferencia sigue siendo un fallo del modelo.

Ningún valor final marcado conocido contradice las referencias congeladas de esta muestra. Esto no prueba que todas las citas impliquen semánticamente todos los valores: las referencias son del asistente y se revisaron los resultados y pasajes críticos, sin revisor humano independiente. El ajuste posterior usa los hallazgos de la ronda, por lo que no se presenta como validación independiente final.

Antes de un piloto público falta mejorar la selección de citas y la interpretación de importes fijos/rangos obligatorios, comprobarlo con otra muestra y revisar las referencias con una persona. Las condiciones capturadas no son una lista exhaustiva de requisitos de postulación. La mejora queda disponible para evaluación editorial, con publicación automática deshabilitada.
