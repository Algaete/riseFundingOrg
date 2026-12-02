# Catálogo Chile y preparación de evaluación — 02-12-2026

Lote acotado de cuatro fichas: DIRAC Artistas 2027, Cisco Youth Leadership 2027, Conservation Food & Health (notas conceptuales) y Patrimonio Mundial 2027. Conserva las 55 fichas anteriores. Se esperan 59 públicas y 43 vigentes al revisar el 02-12-2026; aún faltan siete para el mínimo de 50 vigentes de la marcha blanca. Estos conteos cambian al vencer plazos y deben comprobarse después de aplicar.

Las fichas incluyen cobertura del piloto en Chile y sus 16 regiones. Eso representa el país de las organizaciones potenciales; no elimina la exigencia de circulación internacional de DIRAC, la gestión de sitios de Patrimonio Mundial ni otras condiciones particulares. No todas sirven a una ONG de salud.

- DIRAC: hasta USD 12.000 según disciplina, al menos 25% de cofinanciamiento; cierre 04-12-2026 23:59 continental. Beneficiarios 2026 excluidos.
- Cisco: USD 225.000 en dinero, productos por hasta USD 25.000 separados. Edad del líder, tecnología central y financiación anterior de Cisco requieren revisión.
- Conservation Food & Health: monto mínimo/máximo desconocidos; su rango habitual no es obligatorio. Cierre de nota conceptual 22-12-2026 sin hora publicada; etapa completa por invitación.
- Patrimonio Mundial: cierre digital 14-01-2027 23:59 continental. Presupuesto total separado del monto individual; límite especial para nominaciones y condiciones acumuladas por entidad en la ficha.

El esquema actual exige `currency=null` cuando `amountStatus=0`. En CFHF y Patrimonio la moneda queda explícita en el texto y la evidencia; no se inventan límites para llenar el campo monetario. El corpus de extracción puede reconocer esa moneda textual independientemente del contrato de publicación SQL.

Fuentes, páginas de bases y decisiones se conservan en los JSON `chile-catalog-december-2026-12-02` y `chile-catalog-research-2026-12-02` bajo `database/Curation`. Se revisaron visualmente las páginas relevantes de las bases PDF. El ledger registra 26 decisiones y los conflictos de fuentes; no se publican candidatos sin elegibilidad o recepción confirmada.

## Publicación

1. Compilar `tools/FundingPlatform.PilotCatalog` y ejecutar `--verify-december-local` únicamente en SQL descartable `127.0.0.1,14363`, base `res`, con `RF_CATALOG_SQL_TEST_CONFIRMATION=DISPOSABLE-LOCAL-SQL`. El chequeo revierte la transacción: inserción de cuatro, repetición sin cambios, 59 públicas, precisión de montos/plazos, 55 anteriores intactas, fuentes manuales, paginación y 16 regiones. Rechaza una repetición alterada. Los filtros incluyen cerradas para no caducar al vencer los nuevos fondos.
2. Integrar con CI del PR aprobada y verificar CI del commit de main. Registrar el commit del catálogo separado del runtime; no se necesita despliegue API/frontend para este lote de datos.
3. Ejecutar `bash infra/scripts/curate-pilot-dev.sh --preview-december`, con reversión.
4. Aplicar con `RF_CATALOG_DECEMBER_CONFIRMATION=PUBLISH-FOUR-REVIEWED-CHILE-OPPORTUNITIES-20261202` y `--apply-december`. Repetir para comprobar cero cambios. El wrapper comprueba PITR y retira al salir su regla SQL temporal de una sola IP.
5. Comparar los 55 registros previos, las cuatro fichas nuevas y discovery ES/EN; comprobar abiertos, paginación y filtros. Separar estas pruebas de datos de la revisión manual visual de Azure en escritorio/móvil.
6. Guardar resultados efectivos en `artifacts/pilot-next-20261202/`. No marcar una revisión visual como aprobada si el control de navegador no está disponible.

## Preparación de IA

`tools/offline_ai/README.md` documenta 15 casos y el evaluador local. CI valida el contrato y rechaza mutaciones peligrosas. Esto **no acredita calidad de una IA real** ni activa proveedores, trabajadores semánticos o scraping periódico. Antes de activar, acordar el caso de uso y medir un modelo sobre documentos y un conjunto reservado, con revisión humana y costos registrados.

Siguen pendientes la meta de catálogo vigente, evaluación con ONG reales, revisión visual manual de Azure si está bloqueada, decisiones de comunicaciones/membresías y nombre/dominio. No se crean cuentas externas, envían correos ni presentan postulaciones durante esta tarea. No se añaden servicios ni capacidad Azure.
