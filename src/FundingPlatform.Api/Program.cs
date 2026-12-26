using System.Diagnostics;
using Azure.Core;
using Azure.Extensions.AspNetCore.Configuration.Secrets;
using FundingPlatform.Api.Configuration;
using FundingPlatform.Api.Endpoints;
using FundingPlatform.Api.Middleware;
using FundingPlatform.Contracts;
using FundingPlatform.Infrastructure.Configuration;
using FundingPlatform.Infrastructure.Persistence.Sql;
using Microsoft.AspNetCore.Diagnostics.HealthChecks;
using Microsoft.Extensions.Options;
using Serilog;

LocalEnvironmentLoader.TryLoad();
Activity.DefaultIdFormat = ActivityIdFormat.W3C;
Activity.ForceDefaultIdFormat = true;

var builder = WebApplication.CreateBuilder(args);
// Use one application-log destination: Azure Monitor when configured, otherwise local JSON.
// Container Apps also ingests console output, so forwarding to both would duplicate ingestion.
builder.Logging.ClearProviders();
builder.WebHost.ConfigureKestrel(options =>
    options.Limits.MaxRequestBodySize = 1024 * 1024);
builder.Configuration.AddFundingPlatformAliases();

var hasManagedIdentityClientId = Guid.TryParse(
    builder.Configuration["AZURE_CLIENT_ID"],
    out var managedIdentityClientId);
if (!builder.Environment.IsDevelopment() &&
    !builder.Environment.IsEnvironment("Testing") &&
    !hasManagedIdentityClientId)
{
    throw new InvalidOperationException(
        "AZURE_CLIENT_ID debe identificar explícitamente la UAMI de la API.");
}

var azureCredential = AzureRuntimeCredentialFactory.Create(
    hasManagedIdentityClientId ? managedIdentityClientId : null,
    builder.Environment.EnvironmentName);

if (!builder.Environment.IsEnvironment("Testing"))
{
    var keyVaultUri = builder.Configuration["AzureSecurity:KeyVaultUri"];
    if (string.IsNullOrWhiteSpace(keyVaultUri) ||
        !Uri.TryCreate(keyVaultUri, UriKind.Absolute, out var keyVaultEndpoint))
    {
        throw new InvalidOperationException("AzureSecurity:KeyVaultUri no está configurada.");
    }

    builder.Configuration.AddAzureKeyVault(keyVaultEndpoint, azureCredential);
    builder.Configuration.AddEnvironmentVariables();
    builder.Configuration.AddFundingPlatformAliases();
}

builder.AddApiTelemetry(azureCredential);
builder.Services.AddExceptionHandler<DatabaseAvailabilityExceptionHandler>();
builder.Services.AddProblemDetails(options =>
{
    options.CustomizeProblemDetails = context =>
    {
        context.ProblemDetails.Extensions["correlationId"] = context.HttpContext.TraceIdentifier;
        context.ProblemDetails.Extensions["traceId"] =
            Activity.Current?.TraceId.ToString() ?? context.HttpContext.TraceIdentifier;
    };
});
builder.AddHttpServices();

builder.Services.AddSingleton<TokenCredential>(azureCredential);
builder.Services.AddSingleton(TimeProvider.System);
if (!builder.Environment.IsDevelopment() &&
    !builder.Environment.IsEnvironment("Testing"))
{
    builder.Services.AddSingleton<ISqlConnectionFactory>(_ =>
        new UserAssignedManagedIdentitySqlConnectionFactory(
            builder.Configuration,
            managedIdentityClientId));
}
else
{
    builder.Services.AddSingleton<ISqlConnectionFactory, SqlConnectionFactory>();
}
builder.Services.AddSingleton<SqlConnectionVerifier>();

builder.AddFundingServices();
builder.AddOrganizationServices();
builder.AddDocumentServices();
builder.AddMatchingServices();
builder.AddBillingServices();
builder.AddNotificationServices();
builder.AddIdentityServices(azureCredential);
builder.AddApiRateLimits();

var app = builder.Build();
var webOptions = app.Services.GetRequiredService<IOptions<WebOptions>>().Value;

app.UseMiddleware<CorrelationIdMiddleware>();
app.UseMiddleware<SecurityHeadersMiddleware>();
app.UseSerilogRequestLogging(options =>
{
    options.EnrichDiagnosticContext = (diagnosticContext, httpContext) =>
    {
        diagnosticContext.Set("CorrelationId", httpContext.TraceIdentifier);
        if (Activity.Current is { } activity)
        {
            diagnosticContext.Set("TraceId", activity.TraceId.ToString());
            diagnosticContext.Set("SpanId", activity.SpanId.ToString());
        }
    };
});
app.UseExceptionHandler();
app.UseStatusCodePages();
app.UseMiddleware<RequestValidationMiddleware>();
app.UseCors(policy => policy
    .WithOrigins(webOptions.AllowedCorsOrigins)
    .WithMethods("GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS")
    .WithHeaders("Authorization", "Content-Type", "X-Correlation-ID", "Idempotency-Key", "If-Match", "X-Project-If-Match")
    .WithExposedHeaders("ETag", "X-Correlation-ID", "X-Project-ETag", "Retry-After")
    .AllowCredentials());

if (!app.Environment.IsDevelopment() && !app.Environment.IsEnvironment("Testing"))
{
    app.UseHttpsRedirection();
}

app.UseAuthentication();
app.UseAuthorization();
app.UseRateLimiter();

if (app.Environment.IsDevelopment() || app.Environment.IsEnvironment("Testing"))
{
    app.UseSwagger();
    app.UseSwaggerUI();
}

app.MapGet(
        "/",
        () => Results.Ok(new ApiStatusResponse(
            "FundingPlatform.Api",
            "ok",
            typeof(Program).Assembly.GetName().Version?.ToString() ?? "unknown")))
    .WithName("ApiRoot");

app.MapHealthChecks("/health", new HealthCheckOptions
{
    Predicate = registration => registration.Tags.Contains("live")
});
if (app.Environment.IsDevelopment() || app.Environment.IsEnvironment("Testing"))
{
    app.MapHealthChecks("/health/ready", new HealthCheckOptions
    {
        Predicate = registration => registration.Tags.Contains("ready")
    });
}

app.MapFundingOpportunityEndpoints();
app.MapFundingTranslationEndpoints();
app.MapStoryEndpoints();
app.MapInquiryEndpoints();
app.MapOrganizationFundingOpportunityEndpoints();
app.MapFunderEndpoints();
app.MapAdminFundingEditorialEndpoints();
app.MapEditorialCaptureEndpoints();
app.MapFunderWorkspaceEndpoints();
app.MapProfessionalProfileEndpoints();
app.MapConsortiumEndpoints();
app.MapDiscoveryMatchingEndpoints();
app.MapGapRecommendationEndpoints();
app.MapFundingDiscoveryEndpoints();
app.MapAdminImportRunEndpoints();
app.MapAdminSourceDocumentEndpoints();
app.MapAdminFundingDuplicateEndpoints();
app.MapAuthenticationEndpoints();
app.MapExternalAuthenticationEndpoints();
app.MapOrganizationEndpoints();
app.MapOrganizationVerificationEndpoints();
app.MapProjectEndpoints();
app.MapProjectAssetEndpoints();
app.MapAdminProjectEndpoints();
app.MapAdminUserEndpoints();
app.MapAdminOperationsEndpoints();
app.MapPublicProjectEndpoints();
app.MapMarketplaceEndpoints();
app.MapProjectMapEndpoints();
app.MapFundingApplicationEndpoints();
app.MapProjectMatchingEndpoints();
app.MapAdminSemanticEvaluationEndpoints();
app.MapAdminAiExplanationEndpoints();
app.MapSavedSearchAlertEndpoints();
app.MapNetworkingEndpoints();
app.MapBillingEndpoints();

app.Run();

public partial class Program;
