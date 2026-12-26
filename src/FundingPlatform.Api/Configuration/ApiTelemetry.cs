using Azure.Core;
using Azure.Monitor.OpenTelemetry.AspNetCore;
using FundingPlatform.Infrastructure.Observability;
using OpenTelemetry.Instrumentation.AspNetCore;
using OpenTelemetry.Instrumentation.Http;
using OpenTelemetry.Logs;
using OpenTelemetry.Trace;
using Serilog;
using Serilog.Formatting.Json;

namespace FundingPlatform.Api.Configuration;

internal static class ApiTelemetry
{
    public static void AddApiTelemetry(this WebApplicationBuilder builder, TokenCredential azureCredential)
    {
        var applicationInsightsConnectionString =
            builder.Configuration["APPLICATIONINSIGHTS_CONNECTION_STRING"]?.Trim();
        if (!builder.Environment.IsEnvironment("Testing"))
        {
            if (!builder.Environment.IsDevelopment() &&
                string.IsNullOrWhiteSpace(applicationInsightsConnectionString))
            {
                throw new InvalidOperationException(
                    "APPLICATIONINSIGHTS_CONNECTION_STRING es obligatoria fuera de desarrollo.");
            }

            if (!string.IsNullOrWhiteSpace(applicationInsightsConnectionString))
            {
                RequireQueryStringRedaction(builder.Configuration);
                builder.Services.AddOpenTelemetry()
                    .WithTracing(tracing => tracing.AddProcessor<TelemetryPrivacyProcessor>())
                    .WithLogging(logging => logging.AddProcessor<TelemetryLogPrivacyProcessor>())
                    .UseAzureMonitor(options =>
                    {
                        options.ConnectionString = applicationInsightsConnectionString;
                        options.Credential = azureCredential;
                        options.EnableLiveMetrics = false;
                        options.TracesPerSecond = 1.0;
                    })
                    // Azure's Container Apps detector overrides OTEL_SERVICE_NAME with the app
                    // resource name. Apply our alert/query identity last for all three signals.
                    .ConfigureResource(TelemetryResourceIdentity.ConfigureApi);
                builder.Services.Configure<AspNetCoreTraceInstrumentationOptions>(options =>
                {
                    options.RecordException = false;
                    options.Filter = context =>
                        !context.Request.Path.StartsWithSegments("/health");
                });
                builder.Services.Configure<HttpClientTraceInstrumentationOptions>(options =>
                    options.RecordException = false);
                builder.Services.PostConfigure<OpenTelemetryLoggerOptions>(options =>
                {
                    options.IncludeScopes = false;
                    options.IncludeFormattedMessage = false;
                });
            }
        }

        builder.Host.UseSerilog((context, services, loggerConfiguration) =>
        {
            loggerConfiguration
                .ReadFrom.Configuration(context.Configuration)
                .ReadFrom.Services(services)
                .Enrich.FromLogContext()
                .Enrich.WithProperty("Application", "FundingPlatform.Api");
            if (string.IsNullOrWhiteSpace(applicationInsightsConnectionString) ||
                context.HostingEnvironment.IsEnvironment("Testing"))
            {
                loggerConfiguration.WriteTo.Console(new JsonFormatter());
            }
        },
            preserveStaticLogger: false,
            writeToProviders: true);
    }

    private static void RequireQueryStringRedaction(IConfiguration configuration)
    {
        foreach (var setting in new[]
        {
            "OTEL_DOTNET_EXPERIMENTAL_ASPNETCORE_DISABLE_URL_QUERY_REDACTION",
            "OTEL_DOTNET_EXPERIMENTAL_HTTPCLIENT_DISABLE_URL_QUERY_REDACTION"
        })
        {
            if (!string.Equals(configuration[setting], "false", StringComparison.OrdinalIgnoreCase))
            {
                throw new InvalidOperationException(
                    $"{setting} debe ser false para impedir que secretos de query string lleguen a telemetría.");
            }
        }
    }
}
