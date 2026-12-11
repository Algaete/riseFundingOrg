# Captura de páginas oficiales y extracción editorial

El operador puede partir de una URL pública, archivar su HTML, preparar la consulta y el presupuesto de IA, y obtener el informe que acepta el administrador. `editorial_source.py` conecta esos pasos sin copiar el texto a mano. Es un flujo local bajo demanda; la carga y la decisión editorial siguen realizándose en el administrador. No añade todavía un botón de captura ni un servicio de IA en Azure.

## Capturar y preparar

Seleccionar una página oficial cuya consulta esté permitida. El lector admite una URL HTTPS canónica sin credenciales, parámetros, fragmentos ni puerto explícito. Consulta `robots.txt` del mismo host y exige una respuesta válida y permiso para la ruta. Sigue las reglas de grupos, coincidencia más específica, comodines y codificación del [protocolo de exclusión de robots](https://www.rfc-editor.org/rfc/rfc9309.html). También aplica `Crawl-delay` y `Request-rate` cuando puede interpretarlos, con al menos dos segundos entre robots y página. Un retraso mayor de 60 segundos exige otro mecanismo de planificación y detiene este lector. La comprobación de robots no sustituye la revisión de condiciones de uso ni acredita permiso de republicación.

```sh
python3 tools/offline_ai/editorial_source.py capture \
  --source-url https://www.speciesconservation.org/biodiversity-nature-people/conservation-philanthropy/grants/ \
  --id mbz-january-2027-ar-id \
  --scope 'Ventana de enero de 2027 del programa ordinario. Consultar registro y ejecución por separado.' \
  --field cashMax --field currency --field closeDate \
  --field applicantCountryEligible --applicant-country AR \
  --field projectCountryEligible --project-country ID \
  --max-usd 0.10 --output artifacts/mbz-captura-01

python3 tools/offline_ai/editorial_source.py verify \
  --workflow artifacts/mbz-captura-01
```

La captura hace como máximo dos GET, sin seguir enlaces, redirecciones o subrecursos. Rechaza redes privadas, direcciones reservadas y respuestas DNS mixtas; conecta a una dirección validada y verifica TLS con el hostname original. No utiliza proxies del entorno, cookies ni autenticación del sitio. Los límites son 128 KiB para robots, 2 MB de HTML y 600 KB de texto; solo admite UTF-8. Hay timeouts de socket y un límite temporal de lectura del cuerpo, sin reintentos. La resolución DNS utiliza los límites del sistema operativo.

El [parser HTML estándar de Python](https://docs.python.org/3/library/html.parser.html) recoge una única región `main` o `role="main"` completa. Conserva sus secciones, listas y tablas, normaliza espacios y excluye scripts, estilos, plantillas, navegación, formularios y elementos explícitamente ocultos. No ejecuta JavaScript ni calcula estilos externos. Una página dinámica, incompleta o sin una región principal inequívoca requiere otro adaptador o captura revisada; no se sustituye silenciosamente por el texto de toda la página. Los PDF y adjuntos conservan su flujo separado.

La carpeta nueva contiene `capture/source.html`, `capture/source.txt`, `capture/robots.txt`, metadatos, `input.json`, `plan.json` y `workflow.json`. Una captura interrumpida deja su intento y, cuando es posible, un diagnóstico. No se reutiliza una carpeta incompleta. `verify` regenera el texto desde el HTML archivado, verifica las huellas y reconstruye el plan sin acceder a la red.

## Ejecutar con presupuesto y revisar

Revisar el texto completo, ámbito, países, reserva y `workflowSha256`. El tope predeterminado es US$0,10 y el máximo sigue siendo US$1 por ronda; son límites del plan local, no del sistema de facturación del proveedor. Comprobar las tarifas antes de pagar. La captura debe tener menos de 24 horas al ejecutar la IA.

Con `OPENAI_API_KEY` disponible únicamente en el entorno del proceso:

```sh
python3 tools/offline_ai/editorial_source.py run \
  --workflow artifacts/mbz-captura-01 \
  --approved-workflow-sha256 HASH_DEL_FLUJO_REVISADO
```

La huella del flujo vincula captura, normalizador, conector y plan existente. El comando realiza las dos lecturas ya presupuestadas y genera `report.json` y `delivery.json`. Las solicitudes repiten la misma entrada y no comparten respuestas; no son dos fuentes independientes. Un fallo conserva la reserva y los intentos, sin reanudar ni reintentar automáticamente. Las verificaciones de fuente, límites, incertidumbre y citas del [extractor editorial](editorial-extraction-2026-12-06.md) siguen vigentes.

Importar `report.json` siguiendo el [flujo editorial](editorial-ai-review-2026-12-06.md). La captura no acredita autenticidad, vigencia o elegibilidad integral. El informe no completa ni publica campos de la ficha automáticamente. Puede verificarse y reproducirse después de 24 horas; ese límite solo impide una nueva ejecución pagada sobre una captura antigua.

## Detectar cambios sin volver a pagar

Al repetir `capture`, utilizar los mismos argumentos y añadir `--previous artifacts/mbz-captura-01`, con una carpeta de salida nueva. La referencia debe ser una ejecución completada con informe verificable; un intento incierto no sirve como caché. El programa vuelve a consultar robots y página. Si el texto, URL, ámbito, países, modelo, políticas, código y presupuesto coinciden, devuelve `unchanged`. `run` en ese estado vuelve a comprobar la referencia y devuelve el informe anterior con cero llamadas al proveedor.

Si cambia el texto pertinente o el plan, el estado pasa a `ready` y exige revisar la nueva huella antes de gastar. Cambios exclusivamente en navegación exterior no alteran el texto enviado a la IA. La referencia conserva la ubicación original del informe completado; mantener esa carpeta disponible y usarla también en futuras recapturas. Este mecanismo no compara indiscriminadamente fondos distintos ni habilita consultas periódicas.

## Prueba del 11 de diciembre de 2026

La captura real de MBZ permitió la ruta y produjo exactamente los 2.755 bytes de texto archivados el 7 de diciembre, con SHA-256 `e070b0d7d020b7435fdd504bfc7ae30dd1f77f0254eaf9c5e7e07d689c4b4c25`. También reconstruyó el mismo plan editorial; los protocolos y artefactos anteriores permanecen intactos.

La ronda nueva realizó dos llamadas a `gpt-6-luna`, con `store=false`, sin reintentos: 6.996 tokens de entrada y 531 de salida. La estimación superior fue **US$0,0020145**, con reserva US$0,024887 y tope US$0,10. Se contrastaron las [tarifas oficiales](https://developers.openai.com/api/docs/models/gpt-6-luna) ese día; el cálculo utiliza la tarifa conservadora existente y no equivale a una factura.

El informe propone cierre el 31 de enero de 2027, deja monto y moneda desconocidos y retiene ambas preguntas geográficas con sus citas. La fuente todavía indicaba postulaciones cerradas. La recaptura real devolvió `unchanged`; la ejecución de esa rama se comprobó sin credencial y con cualquier envío al proveedor bloqueado por la prueba: cero llamadas adicionales. Es una comprobación de integración sobre una fuente conocida, no una evaluación general de precisión.

Las 169 pruebas Python cubren red pública, robots, límites, extracción, alteraciones de archivos, invalidación del plan, capturas antiguas, fallos sin reintentos y detección de cambios. El informe real pasó dos pruebas locales de interfaz a 390 y 1280 píxeles, español/claro e inglés/oscuro, con autenticación y persistencia simuladas. Se verificaron importación, citas, guardado y recarga exactos, sin completar países, monto, moneda o fecha de la ficha, y sin desbordamiento horizontal ni incidencias graves o críticas de accesibilidad. Se inspeccionaron las capturas de pantalla.

Los artefactos, respuestas, código archivado e informe se conservan en `artifacts/source-capture-20261211/`. Esta prueba no sustituyó el informe guardado en Azure. El importador de APIs/RSS y su cola de Azure continúan siendo el camino para fuentes estructuradas; un siguiente incremento podrá llevar este conector HTML al administrador y a la cola con las mismas comprobaciones.

## Actualización de seguridad necesaria para integrar

La primera ejecución de CI se detuvo al restaurar NuGet por avisos publicados el 8 y 9 de diciembre: [criptografía y procesamiento de documentos](https://github.com/dotnet/announcements/issues/527), [normalización de nombres en Identity](https://github.com/dotnet/announcements/issues/550) y [atestación de passkeys](https://github.com/advisories/GHSA-47j5-f64q-w7xc). Se actualizan las referencias directas de Microsoft de la familia 10.0 a 10.0.16, incluidos Pkcs y Xml. Infrastructure fija además Microsoft.Bcl.Cryptography en 10.0.16: las dependencias transitivas conservaban 10.0.2 y el grupo net10.0 de Pkcs no lo actualiza por sí solo. El SDK pasa a 10.0.405, publicado junto al runtime 10.0.16, y la imagen final de la API se fija en ASP.NET 10.0.16 sobre Ubuntu Noble. Se mantiene la auditoría de vulnerabilidades de NuGet y el tratamiento de advertencias como errores.

La captura local no requiere despliegue, pero estas correcciones de la API sí necesitan reconstruir y desplegar su imagen. El despliegue se registra por separado en los artefactos de entrega; actualizar referencias en el repositorio no demuestra por sí solo que un servicio en Azure esté actualizado.
