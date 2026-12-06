# Fechas completas con evidencia — 06-12-2026

El PR #50 quedó integrado en `main` como `f336b89163983bfffec7bded3225938457b92318`, con los tres controles aprobados y el árbol idéntico al probado. Esta continuación corrige el contrato que permitía devolver `unknown` como valor de fecha y añade un control local contra años inventados.

## Comportamiento

La política optativa `deadlinePolicy: explicit-calendar-v1` requiere `evidence-ids-v1` y el campo `closeDate`. El esquema de la API exige formato `date` y patrón ISO `YYYY-MM-DD`, con años entre 1000 y 9999. Si falta una fecha completa, el modelo debe devolver un inventario vacío; no se sustituye `unknown` por una fecha inventada. El control local de calendario permanece activo para rechazar días imposibles incluso si un proveedor incumple el esquema.

Una afirmación de cierre en el ámbito solicitado debe contener una expresión reconocible de día, mes y año en sus citas. Se reconocen fechas completas con meses en español o inglés, abreviaturas comunes, ordinales ingleses, fechas con año primero y fechas numéricas cuyo orden es inequívoco. `04/05/2027` no se interpreta según un país supuesto. Un año cercano, una URL, el nombre del ciclo o la fecha actual no completan una regla sin año.

Solo se reconstruyen fragmentos que sean contiguos en el mismo segmento y versión de texto. No se unen páginas distintas ni se salta un pasaje para fabricar una fecha. Los cierres contradictorios siguen produciendo conflicto; una fecha sin soporte retiene únicamente su campo. Las políticas anteriores no cambian sus solicitudes ni resultados.

Este control confirma presencia literal y validez de calendario, no que la fecha corresponda semánticamente al cierre correcto. Fechas de apertura, consultas y resultados dependen todavía de la clasificación de ámbito y de revisión editorial. El reconocedor es conservador: formatos no cubiertos, intervalos de fechas o fechas cuyo contexto de año esté en otra expresión pueden quedar retenidos aun siendo interpretables por una persona. No convierte zonas horarias ni extrae la hora límite.

## Verificación local

Pasaron **110 pruebas** antes de usar la API. Incluyen fechas imposibles, bisiestos, recurrencias, ausencia de año, fechas numéricas ambiguas, fragmentos contiguos frente a saltos de texto, conflictos, aislamiento de errores y vínculo del esquema/prompt al plan.

La reejecución local de la ronda anterior reproduce exactamente sus 19 casos y 76 campos. Además, se contrastaron sus 16 afirmaciones de fecha aceptadas: las 16 tienen soporte reconocido por el nuevo control. Esa revisión local detectó inicialmente dos variantes de escritura —`del` antes del año y coma después del mes en fechas inglesas— que se añadieron antes de las llamadas pagadas. Se conserva el diagnóstico inicial y la comprobación final; no se ajustaron referencias.

## Ensayo dirigido

Se congelaron cuatro documentos públicos ya usados (Thrasher, Rainforest Trust, Descúbreme y FPA Forjadores) y un caso sintético de ambigüedad numérica. Se solicita únicamente `closeDate`. Es una regresión dirigida y prueba de integración del esquema, **no una muestra nueva ni una medición de precisión general**. Los documentos se conservan íntegros, con los mismos hashes y ámbitos; las referencias de cierre son las de la ronda anterior.

El plan `bc282e5f54e4ec9827db8325a352a4df6ce673119ba4e4ecd2739f65b0aeef9f` fija diez consultas y reserva **US$0,14886300**, dentro del límite de US$1. Se mantienen `gpt-6-luna`, razonamiento `low`, `store=false`, salida máxima de 8.192 tokens y ausencia de herramientas, proxies, redirecciones y reintentos automáticos. La credencial se carga solo en memoria; no se envían perfiles de ONG ni datos privados.

Los formatos y patrones usados están documentados en [Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs), consultado el 06-12-2026. Las tarifas conservadoras siguen siendo las verificadas ese día en [precios oficiales](https://developers.openai.com/api/docs/pricing): US$0,25/millón de entrada y US$0,50/millón de salida, con los multiplicadores de contexto largo del evaluador. Una estimación por tokens no es factura ni saldo de cuenta.

## Resultado

Las diez consultas terminaron con salida válida y sin reintentos. Los cinco casos coinciden con las referencias congeladas en la combinación de ambas pasadas:

| Caso | Resultado de cierre |
| --- | --- |
| Thrasher, concepto para decisión de otoño 2027 | `2027-01-12` |
| Rainforest Trust, fechas recurrentes sin año | Desconocido, sin afirmaciones |
| Fondo Descúbreme 2027 | `2026-12-01` |
| FPA Forjadores 2027 | `2026-12-15` |
| Fecha numérica sintética `04/05/2027` | Desconocido, sin afirmaciones |

El costo superior estimado por tokens fue **US$0,01567800**, frente a la reserva de US$0,14886300. Las seis afirmaciones de fecha de los tres casos conocidos tienen citas válidas y una fecha completa reconocida. En Descúbreme, la pasada inversa utiliza dos bloques contiguos para completar la fecha, sin saltar texto ni páginas.

Rainforest dejó de producir el literal inválido `unknown`; ambas pasadas expresan correctamente la ausencia de una fecha completa. Esta ronda solicita solo el cierre: no vuelve a medir ni resuelve las discrepancias anteriores de moneda, territorio y montos. Tampoco sustituye la revisión editorial independiente. La implementación, los documentos y las referencias permanecieron iguales desde la congelación previa a las llamadas.

## Evidencia y reproducción

Las fuentes, respuestas, diagnósticos y código congelado están en `artifacts/deadline-evidence-20261206/`, fuera de Git. El manifiesto, las referencias y el caso sintético están versionados. CI ejecuta pruebas locales sin claves ni llamadas pagadas.

```sh
python3 -m unittest discover -s tests/offline_ai -v
python3 tools/offline_ai/conflict_evaluation.py plan \
  --bundle artifacts/deadline-evidence-20261206/inputs.json \
  --references database/Evaluation/chile-deadline-2026-12-06.expected.json
```

La política solo se usa en evaluación editorial; no activa IA pública, publicación de fichas ni cambios en Azure.
