# Cómo encontrar y corregir un error

Empieza con la pantalla que falló. En las herramientas de desarrollo del navegador, abre **Red**, repite la acción con datos de prueba y anota la hora, el método, la ruta sin parámetros, el estado HTTP y el encabezado de respuesta `X-Correlation-ID`. En algunas respuestas de error también aparece `correlationId`. En Administración → Errores revisa la categoría de los fallos operativos. Para buscar una solicitud concreta por correlación en Application Insights sigue la [guía de observabilidad](observability.md). Omite claves, cookies, enlaces de acceso y cuerpos con datos personales.

## Dónde empezar

Las rutas de interfaz parten de [features](../../frontend/funding-platform-web/src/features/). El [router](../../frontend/funding-platform-web/src/router.tsx) enlaza cada página y [los textos](../../frontend/funding-platform-web/src/i18n/) están separados por idioma. En C#, abre los archivos desde esta tabla y usa «Ir a definición» para seguir el método.

| Problema | Pantalla | Entrada HTTP | Regla o servicio | Datos o envío |
| --- | --- | --- | --- | --- |
| Registro, acceso o recuperación | [Formularios](../../frontend/funding-platform-web/src/features/auth/auth-forms.tsx) | [Auth](../../src/FundingPlatform.Api/Endpoints/AuthenticationEndpoints.cs) | [Registro y recuperación](../../src/FundingPlatform.Application/Authentication/AuthenticationService.Accounts.cs) · [Ingreso](../../src/FundingPlatform.Application/Authentication/AuthenticationService.cs) | [Usuarios y enlaces](../../src/FundingPlatform.Infrastructure/Identity/Persistence/SqlAuthenticationRepository.cs) · [Correo](../../src/FundingPlatform.Infrastructure/Identity/Email/) |
| Alta o edición de ONG | [Organización](../../frontend/funding-platform-web/src/features/organizations/organization-pages.tsx) | [Organizaciones](../../src/FundingPlatform.Api/Endpoints/OrganizationEndpoints.cs) | [Perfil](../../src/FundingPlatform.Application/Organizations/OrganizationProfileService.cs) | [Repositorio](../../src/FundingPlatform.Infrastructure/Persistence/Organizations/SqlOrganizationRepository.cs) |
| Verificación de ONG | [Administración](../../frontend/funding-platform-web/src/features/admin-organizations/admin-organization-pages.tsx) | [Revisión](../../src/FundingPlatform.Api/Endpoints/OrganizationVerificationEndpoints.cs) | [Decisión](../../src/FundingPlatform.Application/Organizations/OrganizationVerificationService.cs) | [Historial](../../src/FundingPlatform.Infrastructure/Persistence/Organizations/SqlOrganizationVerificationRepository.cs) |
| Proyecto | [Proyectos](../../frontend/funding-platform-web/src/features/projects/) | [Proyectos](../../src/FundingPlatform.Api/Endpoints/ProjectEndpoints.cs) | [Edición](../../src/FundingPlatform.Application/Projects/ProjectService.cs) · [Estados](../../src/FundingPlatform.Application/Projects/ProjectWorkflowService.cs) | [Repositorio](../../src/FundingPlatform.Infrastructure/Persistence/Projects/SqlProjectRepository.cs) |
| Adjuntos del proyecto | [Panel](../../frontend/funding-platform-web/src/features/projects/project-assets-panel.tsx) | [Archivos](../../src/FundingPlatform.Api/Endpoints/ProjectAssetEndpoints.cs) | [Carga](../../src/FundingPlatform.Application/ProjectAssets/ProjectAssetService.cs) · [Validación](../../src/FundingPlatform.Application/ProjectAssets/ProjectAssetValidation.cs) · [Escaneo](../../src/FundingPlatform.Application/ProjectAssets/ProjectAssetScanService.cs) · [Resultados](../../src/FundingPlatform.Application/ProjectAssets/ProjectAssetResults.cs) | [Repositorio](../../src/FundingPlatform.Infrastructure/Persistence/ProjectAssets/SqlProjectAssetRepository.cs) |
| Importaciones | [Listado y detalle](../../frontend/funding-platform-web/src/features/imports/admin-import-pages.tsx) | [Importación](../../src/FundingPlatform.Api/Endpoints/AdminImportRunEndpoints.cs) | [Ejecución](../../src/FundingPlatform.Application/Imports/ImportRunService.cs) | [Repositorio](../../src/FundingPlatform.Infrastructure/Persistence/Imports/SqlImportRunRepository.cs) |
| Fondos visibles y filtros | [Catálogo](../../frontend/funding-platform-web/src/features/funding/funding-opportunities-api.ts) | [Fondos](../../src/FundingPlatform.Api/Endpoints/FundingOpportunityEndpoints.cs) | [Catálogo](../../src/FundingPlatform.Application/FundingOpportunities/FundingOpportunityCatalogService.cs) | [Repositorio](../../src/FundingPlatform.Infrastructure/Persistence/FundingOpportunities/SqlFundingOpportunityRepository.cs) |
| Edición de fondos | [Editor](../../frontend/funding-platform-web/src/features/funding/admin-funding-pages.tsx) | [Administración](../../src/FundingPlatform.Api/Endpoints/AdminFundingEditorialEndpoints.cs) | [Edición](../../src/FundingPlatform.Application/FundingOpportunities/FundingOpportunityEditorialService.cs) | [Repositorio](../../src/FundingPlatform.Infrastructure/Persistence/FundingOpportunities/SqlFundingOpportunityEditorialRepository.cs) |

## Cómo seguir una solicitud

```mermaid
flowchart LR
    UI[React] -->|HTTP| API[Api / Endpoints]
    API --> Servicio[Servicio de aplicación]
    Servicio --> Reglas[Core]
    Servicio --> Puerto[Interfaz del repositorio]
    Adaptador[Infrastructure] -. implementa .-> Puerto
    Adaptador --> Dapper --> SQL[(Azure SQL)]
```

[Program.cs](../../src/FundingPlatform.Api/Program.cs) define el orden de arranque. En [Configuration](../../src/FundingPlatform.Api/Configuration/) cada módulo conecta sus servicios y valida sus opciones. Si recibes HTTP 429, busca el nombre de la política del endpoint en [ApiRateLimits](../../src/FundingPlatform.Api/Configuration/ApiRateLimits.cs).

Sigue la interfaz hasta su implementación. En el alta de ONG, por ejemplo, busca `CreateAsync` y luego `FundingPlatform_usp_Organization_CreateForUser` en [las migraciones](../../database/Migrations/). Si hay varias definiciones, comprueba cuál se aplicó en tu ambiente. Para cambiar el esquema o un procedimiento crea una migración nueva con su prueba en [database/Tests](../../database/Tests/).

Para un problema de acceso, localiza el paso que falla en [sesiones](../../src/FundingPlatform.Application/Authentication/AuthenticationService.Sessions.cs), [segundo factor](../../src/FundingPlatform.Application/Authentication/AuthenticationService.Mfa.cs) o [inicio con Microsoft](../../src/FundingPlatform.Application/Authentication/AuthenticationService.External.cs). [IdentityServices](../../src/FundingPlatform.Api/Configuration/IdentityServices.cs) conecta esas reglas con [Identity](../../src/FundingPlatform.Infrastructure/Identity/IdentityCredentials.cs) y [la auditoría](../../src/FundingPlatform.Infrastructure/Identity/AuthenticationAudit.cs). Puedes comprobar ambos tipos de ingreso con [AuthenticationFlowTests](../../tests/FundingPlatform.IntegrationTests/AuthenticationFlowTests.cs).

Hay reglas que se ejecutan en procedimientos SQL, como la [espera de cinco minutos entre enlaces](../../database/Migrations/004_security_token_reissue_cooldown.sql). Los trabajos de cola se investigan en [Workers](../../src/FundingPlatform.Workers/) y [ExtractionWorkers](../../src/FundingPlatform.ExtractionWorkers/).

## Si alguien no recibe el correo

1. Busca la solicitud a `/api/v1/auth/register`, `/api/v1/auth/resend-verification` o `/api/v1/auth/forgot-password`. Un 202 es deliberadamente genérico. Puede no haberse generado un mensaje. Comprueba la espera entre solicitudes y si corresponde confirmar el correo o recuperar la contraseña.
2. Revisa la opción `Email__Enabled` de la API. Si se envió el mensaje, contrasta la hora con las métricas del proveedor y revisa Spam. La entrega al servidor de correo y la carpeta asignada por Gmail son pasos distintos.
3. Para cambiar el diseño abre [IdentityEmailTemplate.cs](../../src/FundingPlatform.Infrastructure/Identity/Email/IdentityEmailTemplate.cs). Para revisar el remitente y la URL abre [AzureCommunicationIdentityEmailSender.cs](../../src/FundingPlatform.Infrastructure/Identity/Email/AzureCommunicationIdentityEmailSender.cs). La duración se toma de `Authentication:SecurityToken`.

## Reproducir y entregar la corrección

Comprueba la rama y la base de datos de destino antes de escribir. Una aplicación local puede seguir conectada a Azure dev. Usa datos ficticios en un entorno aislado. Identifica la versión web por `/deploy-meta.json` y la API por su revisión e imagen en Azure Container Apps. `/health` indica que la API responde. Comprueba además la ruta que falló.

Desde la raíz, con el SDK indicado en [global.json](../../global.json) y las [dependencias instaladas](../../README.md#instalación), ejecuta las pruebas del caso. Cambia el filtro según el área.

```sh
dotnet test tests/FundingPlatform.UnitTests --filter "FullyQualifiedName~IdentityEmailTests|FullyQualifiedName~ArchitectureSmokeTests|FullyQualifiedName~ProjectAssetSecurityTests|FullyQualifiedName~OrganizationProfileServiceTests"
dotnet test tests/FundingPlatform.IntegrationTests --filter "FullyQualifiedName~OrganizationEndpointTests|FullyQualifiedName~OrganizationVerificationEndpointTests|FullyQualifiedName~AuthenticationFlowTests|FullyQualifiedName~ProjectAssetEndpointTests"
cd frontend/funding-platform-web
npm test -- src/features/auth src/features/organizations src/features/imports
```

Si usas el SDK del repositorio en macOS o Linux, sustituye `dotnet` por `./.dotnet/dotnet`. Agrega una prueba que reproduzca el fallo, corrige la capa responsable y repite la prueba. Conserva un ejemplo con el resultado esperado en el PR.

Para Azure dev espera a que pase la [integración continua](../../.github/workflows/ci.yml) y publica el commit integrado en main. Si cambia la API, usa [API dev](../../.github/workflows/api-dev.yml). Si cambia la web, usa [frontend dev](../../.github/workflows/frontend-dev.yml) conservando sus opciones vigentes. Cuando cambian ambas, valida la API primero. Comprueba la ruta afectada tras publicar. Ante una regresión, conserva la revisión previa, identifica el cambio y revierte el código por PR. Evalúa por separado la compatibilidad de los datos antes de volver a una versión anterior.
