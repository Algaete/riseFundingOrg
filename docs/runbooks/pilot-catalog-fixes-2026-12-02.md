# Ajustes del catálogo del piloto — 2 de diciembre de 2026

Este registro conserva la preparación y las verificaciones previas a la publicación.
Los pendientes descritos abajo corresponden a ese corte; el resultado efectivo del
release se registra por commit y etapa en `artifacts/pilot-fixes-20261202/validation.json`.

## Problema y cambio

Al abrir una ficha desde una lista desplazada, se conservaba la posición vertical.
La navegación pública incorpora `ScrollRestoration` de React Router para iniciar
las nuevas rutas desde arriba y utilizar las posiciones del historial.
Referencia: [componente oficial](https://reactrouter.com/api/components/ScrollRestoration).

El buscador avanzado mostraba un guion como mínimo en montos máximos y confundía
recepción continua con fecha desconocida. La migración 068 proyecta los cuatro
campos de plazo ya revisados, con UTC explícito, sin cambiar filtros, paginación,
publicación ni traducciones. La API conserva esos campos al localizar resultados.
Buscador y fichas comparten ahora los formatos de montos y plazos ES/EN.

El documento de requerimientos incorpora decisiones confirmadas: Chile en la
marcha blanca, eslogan y máximo US$200 mensuales de infraestructura y servicios.
Las decisiones comerciales, responsables y fechas no confirmadas siguen abiertas.

## Medición y vigencia

Antes de la consulta, Azure SQL informó `Paused`, mínimo 0,5 vCore y autopausa
60 minutos. La primera consulta válida pública tardó 2,947 s y la segunda 0,892 s;
la segunda página tardó 0,568 s y el filtro abierto 1,090 s. La lentitud de 25 s
observada el 24 de noviembre no se reprodujo. La pausa es una condición observada,
no una demostración de la causa exacta de aquella demora. Se conserva el aviso
existente de espera y el reintento explícito; no se aumenta capacidad ni se añade
un temporizador para mantener SQL despierto.

A las 17:37 UTC del 02-12-2026: 55 fichas públicas, 39 vigentes para Chile, 13 con
cierre vencido y 3 con plazo desconocido. El filtro vigente coincide exactamente
con los plazos estructurados de las 55 fichas. No se modifican filas del catálogo,
no se inventan ciclos siguientes ni se retiran fichas históricas. La verificación
de fechas no sustituye una nueva revisión de todas las bases oficiales.

## Validación y publicación

Pruebas locales realizadas: 1.183 unitarias .NET, 497 de integración y 1.287 tests frontend; lint, build y tipos E2E; SQL
local con preflight revertido, aplicación de una migración, reapply cero y 68
smokes correctos. El primer arranque local se reintentó después de esperar que SQL
estuviera listo; el contenedor se detiene al terminar. Pruebas HTTP comprueban que
las traducciones preservan el tipo, precisión, instante UTC y zona del plazo.
Se incorporan regresiones de navegador a 390 y 1280 px para abrir una ficha desde
el final de una lista desplazada.

Orden de release: CI del PR → merge y CI del SHA de main → migración 068 con
`check-dev-database.sh --release` → API existente → frontend con
`editorial_translations: true` → comparación pública de datos y revisión visual.
El script SQL abre solo la IP del equipo y retira su regla temporal al salir.
La publicación debe verificar el SHA exacto; la evidencia efectiva de cada etapa
se conserva en `artifacts/pilot-fixes-20261202/`, no versionado. Esta descripción
del procedimiento no afirma que una etapa pendiente ya se haya publicado.

No se activan IA pagada, descubrimiento periódico, adjuntos, cobros ni dominio.

## Bloqueo externo de publicación

GitHub reportó el 02-12-2026 una incidencia de Webhooks y Actions, con ejecuciones
que se retrasan o no arrancan: [incidente oficial](https://www.githubstatus.com/incidents/121bhnw0ptrb).
El PR 39 no generó checks al crearse ni al reabrirse. Se probó un disparo manual,
aceptado por la API, pero sin ejecución visible; no se conserva un cambio al
workflow porque la causa está en el servicio externo. No se fusiona ni se publica
sin las comprobaciones del commit exacto.

El preflight real de Azure fue correcto: 1 migración/1 lote, 68 smokes, 23 checks
de mapa y 13 de traducciones. Todos los cambios se revirtieron y la regla temporal
de una IP se retiró. La migración 068 aún no está aplicada definitivamente.

## Revisión visual local completada

Chrome nativo confirmó en la compilación local el salto al encabezado al abrir la
ficha regular de Het Actiefonds desde el final del catálogo. El explorador mostró
los tres resultados, sus importes máximos con «Hasta» y «Recepción continua».
En una vista de 390 × 844 se verificaron los textos legibles y la apertura de la
ficha desde resultados desplazados. Se restauró la vista normal y se cerraron las
herramientas de desarrollo. Las capturas y `visual-review.json` registran los casos.

La vista utiliza una captura de los 55 registros públicos; los cuatro campos de
plazo del explorador se completan desde la lista pública canónica para representar
el contrato propuesto. Esto valida la presentación y navegación local, no el
release en Azure. No se ejecutó aún la suite E2E de navegador; quedó incorporada y
comprobada en tipos. La revisión visual de Azure sigue pendiente de la publicación.
