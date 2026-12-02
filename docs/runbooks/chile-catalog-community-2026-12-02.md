# Catálogo comunitario y de investigación — 02-12-2026

Tres incorporaciones verificadas: FONDAVE Valdivia 2027, notas conceptuales de GFCF e IDeA I+D 2027. El lote conserva las 59 fichas anteriores. Se esperan 62 públicas y 46 vigentes al 02-12-2026, sujeto a comprobación en Azure y al paso del tiempo. La meta de 50 vigentes sigue pendiente; no se publican candidatos sin recepción o elegibilidad acreditadas para completar la cifra.

## Condiciones que deben conservarse

- **Valdivia:** sólo organizaciones bajo Ley 19.418 o 19.712 con domicilio y ejecución en esa comuna. Región interna 13 (Los Ríos), no cobertura nacional. Hasta CLP 3 millones por proyecto, separado de la bolsa de CLP 100 millones. Entrega física hasta 11-12-2026 14:00 de Chile (`17:00Z`); `remoteApplication=1` (No). Difusión mínima 5%, límites de honorarios y certificados obligatorios. No es un fondo para cualquier fundación de la región.
- **GFCF:** consultas/notas conceptuales continuas, con selección y propuesta completa posterior por invitación. Enfocado en filantropía comunitaria, recursos locales y apoyos a terceros. Latinoamérica admite Chile; no equivale a aceptación automática. Rango habitual USD 7.000–20.000 en texto; `amountStatus=0`, moneda y límites estructurados nulos conforme al esquema. Español permitido en nota conceptual, normalmente inglés en propuesta completa.
- **ANID:** personas jurídicas chilenas sin fines de lucro con I+D estatutaria y capacidad científica. Privadas: dos años de constitución; experiencia de entidad **o equipo**, por eso no se exige experiencia institucional con un booleano. Tope solicitado CLP 230 millones; suplemento de zonas extremas descrito separadamente. Aportes 30% de beneficiarias y 15% de asociadas, ambos sobre subsidio. Nuevas entidades FONDEF: antecedentes al menos 30 días antes del cierre. Las asociadas no reciben subvención. Cierre 12-01-2027 17:00 (`20:00Z`).

Las bases PDF fueron revisadas visualmente en páginas pertinentes. Evidencia y fuentes por campo en `database/Curation/chile-catalog-community-2026-12-02.json`; ledger de 28 decisiones en el JSON de investigación del mismo lote. El ledger diferencia convocatoria cerrada, futura, invitación, intermediación y datos pendientes. No constituye una evaluación de IA.

## Verificación y publicación

1. Compilar `tools/FundingPlatform.PilotCatalog`. Ejecutar `--verify-community-local` sólo en SQL descartable `127.0.0.1,14363`, base `res`, con `RF_CATALOG_SQL_TEST_CONFIRMATION=DISPOSABLE-LOCAL-SQL`. Siembra lotes previos dentro de una transacción que revierte, verifica tres inserciones, repetición sin cambios, 62 públicas, 59 previas intactas, campos críticos y filtros de las 16 regiones. Valdivia debe aparecer sólo en Los Ríos y GEF conservar su cobertura anterior. Una repetición alterada debe rechazarse.
2. Integrar PR con sus tres controles obligatorios aprobados y verificar CI de main. Lote exclusivo de datos: no requiere republicar API/frontend ni alterar servicios.
3. Tomar instantánea pública de referencia y ejecutar `bash infra/scripts/curate-pilot-dev.sh --preview-community`; comprobar reversión y limpieza de firewall.
4. Con `RF_CATALOG_COMMUNITY_CONFIRMATION=PUBLISH-THREE-COMMUNITY-CHILE-OPPORTUNITIES-20261202`, ejecutar `--apply-community`. Repetir para demostrar idempotencia. El wrapper verifica PITR y retira su regla temporal de una IP.
5. Comparar las 59 previas y tres nuevas mediante API pública; comprobar ES/EN, plazos, filtros y alcance territorial. Guardar resultados en `artifacts/catalog-final-20261202/`, distinguiendo commit de catálogo y runtime.
6. Confirmar reglas SQL temporales retiradas y configuración de capacidad sin cambios. La validación de datos no reemplaza la prueba visual manual en Azure. Si CUA está inaccesible, registrar el bloqueo sin declarar prueba visual aprobada.

No se crean servicios, proveedores de IA, automatizaciones, cuentas, correos ni postulaciones. Siguen pendientes catálogo vigente suficiente, revisión visual manual, piloto con ONG reales, evaluación de IA con documentos completos, decisiones comerciales y dominio.
