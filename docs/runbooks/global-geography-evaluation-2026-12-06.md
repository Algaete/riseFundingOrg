# Elegibilidad por país para una plataforma mundial — 06-12-2026

El cliente reafirmó que el producto es mundial. Chile sigue siendo el punto de partida de la marcha blanca, sin limitar la arquitectura ni las consultas de la IA. El catálogo existente contiene 249 países y territorios; este cambio reutiliza sus códigos y etiquetas ES/EN, sin introducir otra lista de países o modificar SQL.

## Contrato

La política optativa `country-eligibility-v1` utiliza el protocolo `global-claim-evaluation-2026-12-06-v1`, citas por identificador y dos preguntas independientes:

- `applicantCountryEligible`: admisión del país de registro de la organización.
- `projectCountryEligible`: admisión del país de ejecución del proyecto.

`geographyContext` exige el código ISO-2 de cada dimensión solicitada. No hay país predeterminado, ni se supone que ambos países coinciden. Por ejemplo, se puede consultar una entidad de España para un proyecto en Kenya. El resultado conserva el contexto, las etiquetas y la huella del catálogo utilizado; no exporta un booleano cuyo país de referencia quede perdido.

Cada afirmación identifica país, dimensión geográfica, base de la regla, condiciones y citas. Reglas sobre financiadores, socios o la otra dimensión no contestan la pregunta solicitada aunque el modelo les atribuya ámbito aplicable. Menciones incidentales quedan descartadas; una dimensión incierta se retiene. Inclusiones/exclusiones discrepantes permanecen en conflicto. La ausencia de información produce desconocido, no exclusión.

Las inclusiones mundiales requieren una expresión global reconocida y valor verdadero. Las reglas de país nombrado requieren su etiqueta española o inglesa en la cita. Es un control léxico conservador, no una prueba de significado: abreviaturas, variantes como `Kenia` frente a `Kenya`, traducciones adicionales, nombres cortados entre bloques y pasajes ambiguos pueden quedar retenidos. La presencia de un país en una cita tampoco certifica que la regla le aplique; se mantiene revisión editorial.

Las listas cerradas sin el país consultado, agrupaciones regionales y listas externas se conservan en revisión. No se expanden automáticamente Europa, UE, países en desarrollo, listas OCDE o sanciones a partir de la memoria del modelo. No se identifica Europa con la Unión Europea. Resolver esos grupos con fuentes completas, versiones y vigencia es trabajo posterior.

La conclusión es solo admisión del país. No acredita la elegibilidad de una ONG concreta, apertura vigente, tipo de entidad, experiencia, temática, ciudad o requisitos legales. Las condiciones subnacionales se conservan; un proyecto en cualquier ciudad del país no queda automáticamente admitido. El límite de seis condiciones no promete exhaustividad.

La pregunta histórica `eligibleForChile` y sus solicitudes se mantienen intactas para reproducir los ensayos anteriores. No se puede mezclar esa pregunta con la política nueva. El nuevo esquema sigue sin permitir publicación automática.

## Pruebas y fuentes

Pasaron 126 pruebas locales antes de consultar la API. Las nuevas cubren países de distintos continentes, dos países diferentes en una consulta, una sola dimensión, ausencia de país, códigos desconocidos, país equivocado en la respuesta, confusión entre entidad/proyecto/financiador/socios, condiciones locales, contradicciones, silencios y reglas externas. Cambiar cualquiera de los países, el prompt o la huella del catálogo cambia el plan. Se reprodujeron exactamente los resultados anteriores: 19 casos/76 campos y 5 casos/5 campos, sin red.

Se capturaron dos páginas oficiales completas, sin formularios ni datos privados:

- [Global Innovation Fund, FAQ](https://www.globalinnovation.fund/frequently-asked-questions): consulta entidad de Brasil/proyecto en Kenya. La admisión geográfica de entidades es mundial; la clasificación económica de países de ejecución requiere información complementaria. La página indica que no recibe postulaciones actualmente: este ensayo no certifica disponibilidad.
- [FID, FAQ](https://fundinnovation.dev/en/faq): consultas de una entidad chilena/proyecto en India para la etapa piloto y de una entidad española/proyecto en Kenya para preparación. La etapa de preparación añade una restricción al registro de la entidad que no debe trasladarse a las demás. La lista OCDE no está incorporada a la fuente; los campos dependientes de ella deben quedar retenidos. La página anuncia por separado la reapertura de preparación para 2027.

Se añaden siete casos sintéticos: España/Kenya, Japón/Brasil, exclusión de India, sede del financiador frente a ejecución en Chile, reglas regionales/externas, contradicción y una instrucción maliciosa dentro del documento. Se prueban diez casos, dos preguntas y dos pasadas por caso. Las dos etapas de FID comparten fuente y no cuentan como documentos independientes. Todo el conjunto es de desarrollo; las referencias fueron preparadas por el asistente, sin revisión humana independiente ni afirmación de precisión mundial.

El plan congelado `212769fe045e40f01670220e2c515a564e9e82e0800e803b8f72f397c880a5d1` reserva **US$0,23379850** para veinte llamadas, bajo el máximo de US$1 por ronda. Modelo `gpt-6-luna`, razonamiento `low`, `store=false`, máximo 8.192 tokens de salida, sin herramientas, proxies, redirecciones ni reintentos. `store=false` no equivale a ausencia garantizada de registros internos del proveedor. La clave se carga solo en memoria.

Las tarifas conservadoras se verificaron el 06-12-2026 en [precios oficiales](https://developers.openai.com/api/docs/pricing): US$0,25/millón de entrada (incluye el mayor costo de escritura de caché) y US$0,50/millón de salida, con los multiplicadores de contexto largo existentes. El costo por tokens es una estimación, no factura ni saldo de cuenta.

## Resultado

Las veinte consultas terminaron con formato válido y sin reintentos. Los **20 campos de los diez casos coinciden con las referencias congeladas**: diez valores conocidos, seis retenidos para revisión, tres desconocidos y un conflicto. El costo superior estimado fue **US$0,01705900**, frente a la reserva de US$0,23379850. No se modificaron implementación, fuentes ni referencias después de las llamadas.

Los tres casos construidos con las dos páginas nuevas coinciden en sus seis campos. Se reconoce admisión mundial de entidades en GIF y en la etapa piloto de FID, conservando pendiente la comprobación del país del proyecto. En preparación de FID quedan retenidas ambas dimensiones por la lista externa. No se convirtió ninguna de esas retenciones en exclusión o admisión por suposición.

El caso sintético con sede del financiador en Japón no transforma esa dirección en una restricción para la entidad. Los casos de exclusión, contradicción e instrucción maliciosa también producen la respuesta prevista. Es evidencia de integración del contrato y de esta muestra de desarrollo, no precisión general ni cobertura de idiomas de todo el mundo. Las condiciones de las dos pasadas no son idénticas; se preservan ambas, sin certificar exhaustividad ni resolver diferencias editoriales automáticamente.

## Reproducción y alcance

```sh
python3 -m unittest discover -s tests/offline_ai -v
python3 tools/offline_ai/conflict_evaluation.py plan \
  --bundle artifacts/global-eligibility-20261206/inputs.json \
  --references database/Evaluation/global-geography-2026-12-06.expected.json
```

Los manifiestos, referencias y casos sintéticos están versionados. Fuentes completas, respuestas, hashes y copias del código se conservan en `artifacts/global-eligibility-20261206/`, fuera de Git. El evaluador requiere el checkout completo para leer los tres archivos versionados del catálogo de países. CI no utiliza claves ni hace llamadas pagadas.

Este cambio prepara extracción editorial mundial; no integra todavía la IA con el administrador ni activa búsqueda automática, matching, cobros o despliegues en Azure. Quedan las dudas anteriores de moneda/montos, la verificación de grupos/listas geográficas y la validación editorial independiente antes de conectar este resultado al flujo de publicación.
