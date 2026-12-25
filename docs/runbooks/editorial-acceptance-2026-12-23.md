# Seguimiento acotado y persistencia editorial — 23 de diciembre de 2026

## Problema y comportamiento local

Una captura o un análisis detenido dejaba el panel consultando su estado cada tres segundos indefinidamente. Esa lectura pasa por el endpoint administrativo, que carga primero la ficha desde SQL. Dejar la pantalla abierta podía prolongar consultas y consumo sin obtener un resultado nuevo.

El panel mantiene ahora un seguimiento de hasta dos minutos por fase: captura y análisis. Al agotarlo muestra un aviso en español o inglés y conserva la consulta manual «Actualizar estado». Pasar de cola a procesamiento no renueva el plazo; tampoco lo hacen cambiar el idioma, consultar manualmente o recuperar foco/conexión. Una nueva captura o la fase de análisis autorizada tienen su propia ventana. Las consultas se detienen ante error de lectura, piloto no disponible, ficha/fuente desactualizada o un estado terminal. No se reenvían acciones de captura o aprobación por el temporizador.

Código preparado sobre `6b4a19f`, rama local `codex/editorial-acceptance-20261223`, dentro de `tmp/local-dev`. El frontend local de http://localhost:5173 sirve estos cambios. No se hizo commit, push, publicación ni modificación de datos de Azure durante este bloque.

## Verificación realizada

| Comprobación | Resultado |
| --- | --- |
| Suite frontend completa | 1.311 pruebas / 105 archivos, sin fallos |
| Regresiones nuevas del panel | 10 casos: pausa, consulta manual, fases, idioma, errores, caducidad y versiones |
| Playwright editorial | 3 recorridos aprobados: flujo ES/EN a 320/1280 px y pausa/consulta manual a 320 px |
| Build, lint, tipos E2E y diff | Correctos |
| Repositorios y procedimientos SQL reales | 12 comprobaciones aprobadas en SQL Server 2025 local descartable |
| Esquema SQL de esa prueba | 68 migraciones aplicadas únicamente al contenedor nuevo |
| Concurrencia Blob real en Azurite | 1 ganador entre 20 escrituras con el mismo ETag; versiones antiguas rechazadas |
| Artefactos y tamaños | Escritura inmutable y rechazo de lectura que excede el límite |
| Cola real en Azurite | JSON sin base64; visibilidad, eliminación y ausencia de mensajes posteriores comprobadas |
| Reserva mensual en Azurite | 10 reservas aceptadas; la siguiente rechazada |
| Consultas pagadas nuevas | 0 |

La prueba SQL guarda y vuelve a leer el informe completo, citas Unicode, notas y decisiones mediante los repositorios existentes. Confirma una sola nueva versión en borrador, campos editoriales conservados, idempotencia, rechazo de ETag antiguo y fuente incorrecta, y conservación de la revisión histórica después de otra edición. El contenedor `rf-editorial-acceptance-sql-20261223` se creó para esta prueba y se eliminó al terminar; no se tocaron los contenedores anteriores ni Azure SQL.

La comprobación de almacenamiento utilizó puertos 11000–11002 y una cuenta/clave sintéticas en un emulador independiente. Creó nombres únicos y eliminó únicamente sus propios contenedores y colas. No leyó credenciales cloud ni llamó al proveedor.

Evidencia local ignorada en Git: `artifacts/editorial-acceptance-20261223/`, incluidos `sql-checks.log`, `sql-result.json` y `storage-checks.json`. Los logs de frontend y navegador están en `/private/tmp/rf-editorial-*-20261223.log`. El comprobador SQL y el de almacenamiento ya formaban parte del proyecto; no se cambiaron sus validaciones.

El worker de producción fija wheels Linux/CPython 3.13. Para ejecutar su comprobador en este Mac se usó Python 3.13 con las mismas 17 versiones y hashes de los wheels macOS publicados en PyPI, archivados en un lock de pruebas dentro de `artifacts/`. El lock y las dependencias de producción permanecen intactos.

## Estado existente de Azure, solo lectura

Se encontraron cuatro estados de trabajos editoriales históricos. El más reciente, creado el 12/12 a las 00:40:11 UTC, figura `completed`, `reused: true`, sin error, con estimación superior almacenada de coste igual a cero. Esto verifica el estado guardado de esa reutilización, no una factura ni una nueva prueba de generación. No se redespachó ningún mensaje.

Se conserva el vencimiento del piloto `2026-12-31T23:59:59Z`. El trabajo existente de Azure y sus presupuestos no se modificaron ni renovaron.

## Pendientes que siguen abiertos

1. Aceptación con la sesión real del dueño: revisar una ficha en borrador, incorporar un informe, guardar y recargar. Las pruebas de navegador de este bloque usan API simulada; las de SQL usan una cuenta y datos ficticios.
2. Publicar el ajuste de frontend cuando se autorice su entrega. No requiere cambios de API, migraciones ni infraestructura. El workflow debe conservar las opciones de traducciones revisadas y captura editorial ya habilitadas.
3. Decidir la continuidad del piloto antes de su vencimiento; no renovar automáticamente.
4. Adjuntos y demás activaciones aplazadas conservan su estado anterior.

La comprobación de acceso a la sesión real se intentó nuevamente con Computer Use.
El inventario mostró Chrome nativo, pero ningún navegador conectado; al seleccionar
Chrome el control quedó bloqueado y terminó el 24/12 con una continuación expirada.
No se inició sesión, editó una ficha real ni ejecutó la aceptación del dueño por ese
medio. El resultado automatizado anterior se conserva y no se presenta como una
validación de su sesión.
