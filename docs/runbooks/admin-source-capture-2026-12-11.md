# Captura HTML y análisis editorial desde el administrador

La ficha administrativa permite capturar su fuente oficial, revisar el texto y autorizar un análisis de IA. El informe se incorpora como una revisión pendiente de guardar. La captura no modifica montos, fechas, países, estado editorial ni publicación. El catálogo y las consultas geográficas siguen siendo mundiales; país de registro y país de ejecución son dimensiones separadas y opcionales.

## Flujo y límites del piloto

1. Guardar la URL de origen y definir la convocatoria o periodo que se quiere revisar.
2. Pulsar «Capturar página, sin gasto de IA». La API requiere administrador con MFA reciente y la versión vigente de la ficha.
3. Un trabajo de Azure procesa un mensaje de cola y termina. Usa el motor HTML existente: HTTPS público, DNS y dirección de conexión verificados, robots.txt, límites de tamaño/tiempo y ausencia de JavaScript, cookies o redirecciones automáticas. Fuentes incompatibles o bloqueadas requieren otro conector autorizado.
4. Revisar el texto y pulsar «Autorizar análisis de IA». La aprobación vincula fuente, ficha, ámbito, países y hash del plan. Caduca a los 15 minutos; la captura tiene una vigencia máxima de 24 horas para analizar.
5. El motor ejecuta dos lecturas del texto y conserva respuestas, recibos, citas y desacuerdos. Pueden repetir la misma entrada; no constituyen evidencia independiente. Cada respuesta se vincula al identificador de su intento duradero, incluso si ambas solicitudes tienen el mismo hash. El servidor valida el informe antes de ofrecerlo.
6. «Usar informe en la revisión» abre decisiones pendientes. El editor revisa, guarda el borrador y sigue el circuito editorial habitual.

Tope por intento: US$0,10. Reserva mensual conservadora: US$1 y máximo diez intentos de IA; las reservas no se devuelven aunque fallen o cuesten menos. Máximo veinte solicitudes de captura al día UTC. Es un límite de este piloto, no el límite global de facturación de OpenAI. El coste de Azure es independiente. La fecha de caducidad debe configurarse explícitamente en API y trabajador, dentro de 31 días al desplegar.

Una fuente sin cambios puede reutilizar un informe verificado del mismo ámbito y países: cero nuevas llamadas al proveedor. Cambios de código, texto o consulta invalidan esta reutilización. No hay rastreo programado de todo el catálogo.

## Estado duradero y concurrencia

El contenedor Blob privado y la cola se llaman `editorial-captures`, en la cuenta de datos existente. No se necesita una migración SQL. El estado se guarda con ETags y compare-and-swap; los artefactos y manifiestos se crean sin sobrescribir. Los mensajes contienen versión, identificador de ficha, identificador de trabajo y fase, nunca URL ni credenciales.

La transición a `captureProcessing` o `aiProcessing` se persiste antes de cualquier trabajo externo. Una entrega duplicada no reanuda esa operación. Se archivan el intento antes de enviar HTTP y la respuesta original antes de procesarla o iniciar la segunda llamada. La reserva mensual se realiza atómicamente antes de la primera llamada. Un resultado incierto queda retenido y no se cobra otro intento automáticamente. Ante un fallo de transporte se archivan únicamente su categoría, código HTTP y espera indicada numérica; nunca el cuerpo del error, encabezados arbitrarios ni credenciales.

Una respuesta HTTP perdida permite reenviar el mismo identificador. Una operación en cola se puede reenviar o descartar. Solo después de veinte minutos se permite cerrar un proceso detenido; el contenedor tiene un máximo de diez minutos y no reintenta réplicas. El cierre no recupera la reserva de un análisis incierto. Los mensajes caducan a la hora; un editor puede reenviar una solicitud pendiente que siga vigente.

Rutas privadas bajo `/api/v1/admin/funding-opportunities/{id}/source-capture`: GET de estado, POST de captura y POST `/{job}/approve`, `/{job}/dispatch`, `/{job}/close`. Captura, aprobación y reenvío requieren `If-Match`. El cierre no toca la ficha y puede descartar una captura obsoleta. Todas requieren administrador y MFA; las respuestas son `no-store`.

## Despliegue reproducible

La plantilla `infra/modules/editorial-capture.bicep` crea únicamente cola, contenedor, identidad, asignaciones y un Container Apps Job en el entorno existente. La API puede escribir en ese contenedor y enviar mensajes a esa cola. La identidad nueva puede procesarlos, leer sus propiedades, escribir en ese contenedor, descargar del ACR y leer únicamente `editorial-openai-api-key` en Key Vault. No se conceden permisos ARM para iniciar trabajos a la API. Se mantiene OAuth sin claves compartidas de Storage.

El trabajo usa imagen por digest, Python oficial por digest, dependencias por versión/hash y usuario 10001. Configuración: cero ejecuciones mínimas, una máxima, paralelismo uno, 0,5 CPU/1 GiB, tiempo máximo 600 segundos, cero reintentos y sondeo cada 30 segundos. No tiene ingreso público. Los procesos de PDF/Defender y los demás disparadores no se habilitan con este módulo.

Desde un checkout limpio del commit actual de `main`, utilizar `infra/scripts/deploy-editorial-capture.py` con las fases `prepare`, `build`, `deploy`, `enable`, en ese orden. Cada fase requiere `--release-sha`, `--expires`, `--output` y `--confirmation DEPLOY-EDITORIAL-PILOT`. `prepare` necesita también `--env-file` apuntando al archivo local autorizado. Solo lee `FUNDSFORNGOS_API_KEY_OPENAI` y transfiere el valor a Key Vault mediante un archivo temporal con permisos 0600; no lo imprime, archiva ni pasa como argumento. La evidencia guarda solo la referencia de versión.

`prepare` aprovisiona almacenamiento y permisos; `build` envía a ACR solo los archivos del trabajador y sus dependencias explícitas; `deploy` configura el trabajo. Antes de `enable`, publicar la API del mismo commit con el workflow habitual. `enable` conserva la imagen y toda configuración ajena al piloto y verifica que el trabajador esté listo. Finalmente publicar el frontend con `editorial_capture=true` y mantener la opción de traducciones revisadas vigente. No habilitar el frontend antes de la API.

Para detener solicitudes nuevas, deshabilitar `EditorialCapture__Enabled` y retirar la opción del frontend; para detener ejecuciones pendientes, cambiar el trabajo a disparador manual y comprobar que no haya ejecuciones activas. Conservar los registros de presupuesto y evidencias: borrarlos permitiría perder las reservas. La caducidad impide nuevas capturas y llamadas de IA aunque sigan entrando mensajes. Renovar la fecha es una decisión operativa explícita.

## Validación

La actualización local del 23 de diciembre limita las consultas automáticas del
panel a dos minutos por fase de captura o análisis. Un cambio de cola a procesamiento,
de idioma o una lectura manual conserva ese límite. Al agotarse aparece un aviso ES/EN
y «Actualizar estado» permite una consulta manual. Los errores, la caducidad del piloto
y los cambios de fuente o versión detienen el seguimiento automático. Una nueva fase
de análisis autorizada inicia su propia ventana; no se vuelve a enviar la autorización.
Este ajuste aún no está publicado en Azure. Ver [la validación del 23/12](editorial-acceptance-2026-12-23.md).

Las pruebas unitarias verifican presupuesto concurrente, mensajes duplicados, captura sin IA, aprobación, reutilización, artefactos alterados, fallo de proveedor y persistencia antes de HTTP. Los endpoints se prueban con administrador/MFA, versiones vigentes, reintentos y ausencia de modificaciones a la ficha. `verify_local_storage.py` verifica ETags, escrituras inmutables, cuota y mensajes JSON usando exclusivamente Azurite en localhost con una clave sintética.

La prueba Playwright `editorial-capture.spec.ts` usa API simulada, nunca credenciales ni IA reales. Recorre el flujo a 320 y 1280 píxeles, español/claro e inglés/oscuro, comprueba accesibilidad tras las transiciones, texto escapado, aprobación separada y revisión sin guardar. Los resultados reales de despliegue y aceptación se conservan aparte en `artifacts/admin-source-capture-20261211/`; una prueba local no acredita por sí sola la ejecución en Azure.

Referencias: [Container Apps Jobs](https://learn.microsoft.com/en-us/azure/container-apps/jobs), [esquema ARM utilizado](https://learn.microsoft.com/en-us/azure/templates/microsoft.app/2025-01-01/jobs), [Azure Queue SDK](https://learn.microsoft.com/en-us/python/api/azure-storage-queue/azure.storage.queue.queueclient?view=azure-python).
