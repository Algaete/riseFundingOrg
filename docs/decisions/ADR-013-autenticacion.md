# ADR-013 — Reglas de autenticación en Application

25 de diciembre de 2026 · Proposed

## Contexto

El servicio de autenticación mezclaba consultas SQL, ASP.NET Core Identity y reglas de sesión. El ingreso con contraseña y el ingreso externo decidían por separado cuándo exigir segundo factor.

## Decisión

[Application](../../src/FundingPlatform.Application/Authentication/) coordina el registro, el acceso y las sesiones. Ambos ingresos usan `CompletePrimaryAuthenticationAsync`. La autorización de la API y la renovación de sesiones comprueban la vigencia del segundo factor con `AuthenticationPolicy.IsRecentMfa`.

[Infrastructure](../../src/FundingPlatform.Infrastructure/Identity/) implementa la persistencia, Identity, la emisión de credenciales y el registro de eventos. [IdentityServices](../../src/FundingPlatform.Api/Configuration/IdentityServices.cs) conecta las implementaciones. El contrato HTTP, los parámetros de seguridad y los procedimientos SQL se conservan.

## Alternativas y consecuencias

Mantener la lógica en Infrastructure obligaba a probar las reglas junto con SQL e Identity. Separar ahora cada método en un servicio independiente añadiría dependencias y cambios de contrato. Conservar una única interfaz permite buscar los casos de uso por archivo sin cambiar los endpoints.

El riesgo es que las partes de la clase acumulen nuevas responsabilidades. Si cambia el ciclo de vida de una operación o aparece otro proveedor, revisar los límites del servicio y separar la operación que lo requiera. Al cambiar un contrato, comprobar tanto [el acceso simulado](../../tests/FundingPlatform.IntegrationTests/AuthenticationFlowTests.cs) como el flujo completo con SQL temporal.

## Relacionado

[ADR-010 sobre inicio con Microsoft Entra](ADR-010-entra-sso.md) y [guía para corregir errores](../runbooks/corregir-errores.md).
