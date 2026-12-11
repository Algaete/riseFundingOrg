# Extracción de fuentes nuevas para revisión editorial

El operador puede preparar un texto de una fuente nueva, consultar sus campos y exportar un informe para el administrador sin crear respuestas esperadas de evaluación. La herramienta conserva el país de registro de la ONG y el país de ejecución del proyecto por separado. Cada informe requiere contraste con la fuente y decisión editorial antes de modificar o publicar una ficha.

Para partir de una página oficial sin copiar su texto, utilizar el [conector de captura HTML](editorial-source-capture-2026-12-11.md). Archiva la fuente, prepara este mismo protocolo y entrega su informe al flujo de revisión existente; también detecta entradas sin cambios para evitar consultas pagadas repetidas.

## Preparar la fuente y el presupuesto

Guardar una captura completa y pertinente del texto en UTF-8, sin BOM ni caracteres NUL, con un máximo de 600.000 bytes. Registrar la URL HTTPS oficial y el ámbito exacto de la consulta. La herramienta trabaja con el archivo local: no descarga la URL, no verifica su autenticidad y no resuelve enlaces o listas externas. No incluir datos personales ni secretos en la captura.

```sh
python3 tools/offline_ai/editorial_extraction.py prepare \
  --text artifacts/fuente.txt \
  --id convocatoria-ejemplo \
  --source-url https://example.org/convocatoria \
  --scope 'Convocatoria actual: admisión del país de registro y del país del proyecto' \
  --field applicantCountryEligible --applicant-country ES \
  --field projectCountryEligible --project-country KE \
  --output artifacts/fuente.input.json

python3 tools/offline_ai/editorial_extraction.py plan \
  --input artifacts/fuente.input.json --max-usd 1.00 \
  --output artifacts/fuente.plan.json
```

La URL del ejemplo es ilustrativa; debe reemplazarse por la fuente real. También se admiten `cashMax`, `currency` y `closeDate`. Cada dimensión geográfica solicitada exige un código ISO-2 explícito del catálogo existente; no se presupone Chile ni que ambos países coincidan. No se admiten respuestas esperadas ni particiones de evaluación en la entrada.

El plan incluye dos lecturas, huellas del texto, las solicitudes y la implementación, reserva de costo y un `planSha256`. El máximo permitido es US$1 por ronda. La reserva es una estimación conservadora con las tarifas versionadas del evaluador, no un límite de facturación del proveedor. Revisar esas tarifas antes de una ejecución pagada y aprobar el hash exacto. Cambiar texto, URL, ámbito, país, modelo, política, código o presupuesto invalida el plan y exige prepararlo de nuevo.

Desde `editorial-extraction-2026-12-07-v2`, las preguntas geográficas exigen además `dimension-bound-geography-v1`: comprueba formulaciones explícitas en español o inglés que relacionen el país con el registro de entidades o con la ejecución de proyectos. Las formulaciones no reconocidas quedan ambiguas y conservan sus citas. El plan identifica las dos lecturas como repeticiones de la misma entrada y fija también las dependencias indirectas de Python. Para reproducir rondas anteriores debe utilizarse su implementación archivada; no cambiarles el identificador de versión ni recalcular sus huellas.

## Ejecutar y exportar

La clave debe estar disponible únicamente en el entorno del proceso como `OPENAI_API_KEY`, mediante el mecanismo seguro del operador. Este comando no lee `.env`, no imprime credenciales y no incorpora claves al plan. No copiar claves al historial de shell, al informe ni al repositorio.

```sh
python3 tools/offline_ai/editorial_extraction.py run \
  --input artifacts/fuente.input.json --plan artifacts/fuente.plan.json \
  --approved-plan-sha256 HASH_APROBADO \
  --output artifacts/fuente-ronda-01

python3 tools/offline_ai/editorial_extraction.py export \
  --run artifacts/fuente-ronda-01 \
  --output artifacts/fuente.editorial.json
```

La carpeta de ejecución y los archivos de salida deben ser nuevos. Antes de cada consulta se persisten reserva e intento. Un fallo de transporte o protocolo detiene la ronda, conserva la reserva completa y no se reintenta automáticamente. No reutilizar una carpeta ni iniciar otra ronda sin resolver el estado y su presupuesto. Se conserva `store=false`, el modelo y las políticas del evaluador existente; no se añaden herramientas del proveedor.

La exportación exige las dos respuestas completas y vuelve a interpretarlas desde los bytes originales, comprobando hashes, intentos y plan. Un campo inválido permanece retenido; no se transforma en exclusión ni en aprobación. Citas, condiciones, incertidumbres y discrepancias de ambas lecturas se conservan. Ejecutar la exportación con la misma versión del código utilizada para el plan: la huella de implementación evita reinterpretaciones silenciosas.

## Revisar en el administrador

El informe usa `editorial-ai-report-v1` con origen `editorial-extraction`. La API y la web deben incluir soporte para ese origen antes de importarlo. La interfaz lo identifica como extracción solicitada por un editor, distinta de un resultado de evaluación offline. Ambos orígenes exigen las mismas comprobaciones de fuente, citas, versión y permisos.

Seguir el [flujo de revisión y guardado](editorial-ai-review-2026-12-06.md): abrir un borrador, comprobar la URL, cargar el JSON, contrastar afirmaciones y guardar decisiones junto a la ficha. Cargar o consultar el informe no llama a OpenAI. El informe no completa campos automáticamente ni acredita la elegibilidad integral de una ONG.

## Verificación y alcance

Las pruebas locales usan respuestas simuladas para comprobar preparación sin referencias, presupuesto, cambio de plan, persistencia anterior al envío, interrupción sin reintentos, alteraciones de respuestas e informes, países separados y conservación de incertidumbre. También se reproduce sin cambios el plan y el informe de la evaluación geográfica anterior, utilizando sus respuestas reales guardadas. Estas comprobaciones no consumen créditos ni constituyen una nueva evaluación de precisión del modelo.

La [primera ronda con una fuente nueva e IA real](editorial-live-source-2026-12-07.md) documenta los resultados y los límites observados. La [comprobación de evidencia por dimensión](geography-evidence-2026-12-07.md) registra la mejora posterior y su ensayo sobre esa misma captura. Con un solo segmento, las dos lecturas actuales envían el mismo contenido; no prueban un cambio de orden. La generación desde una URL dentro del administrador, los recolectores automáticos y la resolución de listas geográficas externas siguen pendientes. Este incremento no activa un servicio de IA en Azure, no requiere migración SQL y no habilita el módulo pausado de adjuntos.
