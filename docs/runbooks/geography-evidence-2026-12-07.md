# Evidencia geográfica por registro y ejecución

La extracción editorial comprueba ahora que la cita vincule la regla geográfica con el registro de la entidad o con la ubicación del proyecto. La etiqueta propuesta por el modelo deja de bastar. Si la comprobación no reconoce una formulación explícita, conserva la afirmación y sus citas con ámbito ambiguo, y el valor combinado permanece pendiente de revisión.

## Regla y límites

La política `dimension-bound-geography-v1` reconoce un conjunto limitado de formulaciones en español e inglés. Utiliza el catálogo mundial existente, sin país predeterminado. Distingue registros de entidades, ubicaciones de proyectos y menciones incidentales; comprueba la polaridad y evita trasladar el país de una frase a otra. También exige oraciones completas dentro de las citas: puede unir bloques contiguos, pero no saltarse un tramo de la fuente para construir una regla.

Una regla explícita sobre proyectos globales puede respaldar la dimensión de ejecución. No demuestra dónde pueden estar constituidas las organizaciones. Listas externas, excepciones, redacción no reconocida y citas incompletas siguen requiriendo revisión. Esta comprobación no es un verificador semántico general: puede retener evidencia correcta, especialmente cuando un bloque citado contiene otras condiciones. Tampoco descubre todas las restricciones omitidas por el modelo ni acredita la elegibilidad integral de una ONG, la vigencia o la autenticidad de una convocatoria.

El protocolo es `editorial-extraction-2026-12-07-v2`. Los planes fijan las 14 dependencias de Python utilizadas, incluidas las indirectas; el catálogo queda vinculado a las solicitudes. El informe conserva `editorial-ai-report-v1`, compatible con la web y la API actuales. El cambio corresponde a la herramienta local de extracción y no requiere desplegar una aplicación en Azure.

## Ensayo real sobre la captura anterior

Se reutilizó sin modificaciones la captura del 7 de diciembre de 2026 de la [página oficial de subvenciones MBZ](https://www.speciesconservation.org/biodiversity-nature-people/conservation-philanthropy/grants/), con Argentina como país de registro e Indonesia como país del proyecto. El ámbito sigue limitado a la ventana de enero de 2027. Es un caso de desarrollo conocido, no un nuevo banco independiente de precisión.

| Campo | Resultado de la ronda v2 |
| --- | --- |
| Monto y moneda | Desconocidos; la página consultada no los informa. |
| Cierre de enero | 31 de enero de 2027, pendiente de decisión editorial. |
| Registro en Argentina | Desconocido en ambas lecturas; no se propuso admisión mundial de entidades. |
| Proyecto en Indonesia | Retenido; conserva tres afirmaciones ambiguas y sus citas para revisión. |

La fuente estaba cerrada al capturarla y anunciaba una ventana futura. El informe no convierte el fondo en abierto ni completa automáticamente los datos de la ficha. La cobertura de proyectos sigue retenida porque las citas no superan toda la comprobación conservadora; la mejora observada es la abstención sobre el registro y la conservación de las evidencias, no una aprobación geográfica nueva.

Se ejecutaron dos llamadas a `gpt-6-luna`, sin reintentos, con `store=false`. Ambas enviaron exactamente el mismo contenido, sin compartir sus respuestas: son repeticiones, no fuentes independientes. El tope de la ronda fue US$0,10 y la reserva conservadora US$0,024887. El uso devuelto suma 6.996 tokens de entrada y 872 de salida, con estimación superior **US$0,002185** según la política de costos existente. Las [tarifas oficiales](https://developers.openai.com/api/docs/models/gpt-6-luna) se contrastaron el 7 de diciembre; la estimación no es una factura ni un límite del proveedor.

## Reproducción y compatibilidad

El plan de la ronda es `4c2d536ac779198f8e9ce2abc9bc2508d4356e7f220581ecdc8d723acf7836bd`. Los artefactos locales en `artifacts/geography-evidence-20261207/` conservan entrada, implementación, intentos, respuestas originales, recibos e informe. La captura tiene SHA-256 `e070b0d7d020b7435fdd504bfc7ae30dd1f77f0254eaf9c5e7e07d689c4b4c25`. No se incorporan claves a los archivos ni se modifican los artefactos sellados de la primera ronda.

La comparación de los planes completos confirma que las 20 solicitudes de la evaluación geográfica histórica siguen idénticas. Su política anterior permanece disponible para reproducirla. La revalidación local de las respuestas MBZ anteriores está etiquetada como diagnóstico, con cero consultas y sin informe importable: no se atribuyen resultados nuevos al plan pagado anterior. El exportador v2 rechaza planes editoriales v1; estos se reproducen con su implementación archivada.

Pasaron las 150 pruebas Python, que cubren registros y proyectos cruzados, negaciones, excepciones, prefijos de países, contextos partidos entre bloques, citas conservadas y cambios en dependencias que deben invalidar un plan antes de llamar al proveedor. La exportación con la implementación archivada reproduce exactamente el informe real sin nuevas consultas.

El informe real pasó dos pruebas locales de interfaz a 390 y 1280 píxeles, en español/claro e inglés/oscuro, con autenticación y persistencia simuladas. Se comprobaron importación, citas visibles, guardado y recarga exactos, ausencia de desbordamiento horizontal y de incidencias de accesibilidad graves o críticas. Fecha, monto, moneda y países de la ficha permanecen sin completar. Se inspeccionaron las capturas de móvil y escritorio. Esta ronda no reemplazó el informe anterior del borrador en Azure; el nuevo JSON queda disponible para importación editorial.
