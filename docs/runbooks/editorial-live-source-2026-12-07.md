# Primera extracción editorial de una fuente nueva con IA real

El 7 de diciembre de 2026 se ejecutaron dos consultas acotadas sobre la [página oficial de subvenciones del Mohamed bin Zayed Species Conservation Fund](https://www.speciesconservation.org/biodiversity-nature-people/conservation-philanthropy/grants/). La extracción identificó el cierre de la ventana de enero de 2027 y conservó las incertidumbres. Este ensayo comprueba el flujo con una fuente nueva; no mide la precisión general del modelo ni autoriza publicación automática.

## Entrada y presupuesto

Se archivó el contenido completo de `main`, normalizando espacios y excluyendo scripts, estilos y navegación exterior. La consulta solicitó cinco campos exclusivamente para enero de 2027, con Argentina como país de registro de la organización e Indonesia como país del proyecto. No se enviaron datos de una ONG real ni respuestas esperadas.

También se archivaron criterios y preguntas frecuentes para el contraste editorial, pero esas páginas **no formaron parte de la entrada del modelo**. Sus datos no deben atribuirse a esta extracción.

| Concepto | Resultado |
| --- | --- |
| Modelo y API | `gpt-6-luna`, Responses API, `store=false` |
| Consultas / reintentos | 2 / 0 |
| Tope de la ronda / reserva conservadora | US$0,10 / US$0,024378 |
| Estimación superior según tokens devueltos | **US$0,0020225**; no es una factura |
| Tokens de entrada / salida, sumados | 6.584 / 753 |

Las [tarifas oficiales del modelo](https://developers.openai.com/api/docs/models/gpt-6-luna) se contrastaron antes de ejecutar. La estimación conserva la tarifa superior versionada del evaluador; no equivale a un límite de facturación del proveedor. La clave se utilizó en memoria y no se incorporó a los archivos.

## Resultado y revisión de la fuente

| Campo | Resultado exportado | Lectura editorial |
| --- | --- | --- |
| Monto máximo | Desconocido | La página consultada no informa un máximo monetario; las cifras finales son recuentos de subvenciones. |
| Moneda | Desconocida | No se debe incorporar la moneda de otra página sin evidencia separada. |
| Fecha de cierre | 31 de enero de 2027 | Las dos lecturas coinciden con el calendario y la explicación de enero. |
| País de registro: AR | Retenido | Una lectura no encontró evidencia; la otra atribuyó cobertura mundial a entidades pese a reconocer que no estaba explícita. |
| País del proyecto: ID | Retenido | Ambas lecturas propusieron cobertura mundial; la validación literal no aceptó la redacción citada. |

La fuente indicaba que las postulaciones estaban cerradas al momento de la captura y anunciaba apertura para el 4 de enero de 2027. Una fecha futura de cierre no convierte el fondo en una convocatoria abierta. Además, la ventana de septiembre mezcla 2027 en el calendario y 2026 en el párrafo explicativo; esa ventana quedó fuera del ámbito solicitado.

## Límites detectados

La retención geográfica provino del mensaje `Country or worldwide wording absent from cited evidence`: la regla literal reconoce algunas expresiones de cobertura mundial, pero no `global`. **No demuestra que el validador haya distinguido semánticamente entidades y proyectos.** Añadir ese sinónimo sin comprobar la dimensión podría aceptar también la inferencia indebida sobre Argentina. El próximo ajuste debe cubrir esa distinción y conservar la abstención cuando falte evidencia.

El formato editorial actual admite un único segmento. Por ello, las solicitudes `forward` y `reverse` de este ensayo tienen exactamente el mismo hash: son dos lecturas repetidas, no una prueba con orden diferente ni dos fuentes independientes.

La exportación conserva los campos retenidos, pero no sus afirmaciones rechazadas. Los diagnósticos y respuestas originales permanecen en el paquete local para explicar la retención. No se corrigieron las respuestas después de observarlas ni se hicieron más consultas pagadas.

## Evidencia y verificación

La ejecución usó el código de `8e87b50ee5fc495dc6b662d32b79852a3eea2f44`, con plan `a53a8e4e64f6e2e8dc65cddd18322447a26117f86a5207853a45a7ef44db37d2`. El paquete local `artifacts/editorial-live-source-20261207/` conserva capturas, huellas, plan, intentos, respuestas, recibos, informe importable y reproducción sin conexión. Los artefactos están excluidos de Git.

Pasaron las 137 pruebas Python existentes y la reproducción de las respuestas guardadas, sin nuevas consultas. El informe real también pasó dos pruebas locales de interfaz a 390 y 1280 píxeles, español/claro e inglés/oscuro, con autenticación y persistencia simuladas: se conservan el informe, los valores desconocidos y retenidos, sin completar automáticamente fecha, monto, moneda o países. Se verificó accesibilidad después de terminar las transiciones visuales.

La captura visual de la fuente confirma el calendario. Al crear su financiador en Azure se detectó un bloqueo anterior al envío de la convocatoria: el formulario validaba su identificador con `uuid`, mientras que la API devuelve el GUID secuencial de SQL Server. La [distinción de Zod entre UUID y GUID](https://zod.dev/api#uuids) permite conservar la validación del formato sin imponer bits de versión RFC. La corrección usa `z.guid()` y se reproduce en creación y edición, con mayúsculas y minúsculas; el rechazo de identificadores malformados permanece cubierto por la prueba existente.

La corrección pasa las 1.301 pruebas de frontend, lint, comprobación de tipos y compilación. La verificación posterior al despliegue debe guardar el informe real, volver a leerlo mediante la API y comprobar que la ficha permanece en borrador sin valores completados automáticamente. Sus recibos y capturas corresponden al paquete local de evidencia de esta ronda.

## Siguiente incremento

Conservar este ensayo como caso de diagnóstico y preparar controles separados para evidencia sobre entidades y proyectos antes de ampliar el vocabulario de cobertura mundial. La captura automática desde una URL, la composición de varias páginas con procedencia propia y el control de convocatorias abiertas/cerradas siguen pendientes. El módulo de adjuntos permanece pausado.
