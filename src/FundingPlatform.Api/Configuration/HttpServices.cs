using FundingPlatform.Api.Health;
using Microsoft.Extensions.Diagnostics.HealthChecks;

namespace FundingPlatform.Api.Configuration;

internal static class HttpServices
{
    public static void AddHttpServices(this WebApplicationBuilder builder)
    {
        builder.Services.AddEndpointsApiExplorer();
        builder.Services.Configure<RouteHandlerOptions>(options => options.ThrowOnBadRequest = true);
        builder.Services.AddSwaggerGen();
        builder.Services.AddCors();

        var configuredCorsOrigins = builder.Configuration["ALLOWED_CORS_ORIGINS"];
        var configuredFrontendBaseUrl = builder.Configuration["FRONTEND_BASE_URL"];

        builder.Services
            .AddOptions<WebOptions>()
            .Bind(builder.Configuration.GetSection(WebOptions.SectionName))
            .Configure(options =>
            {
                if (!string.IsNullOrWhiteSpace(configuredCorsOrigins))
                {
                    options.AllowedCorsOrigins = configuredCorsOrigins
                        .Split(',', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries);
                }

                if (!string.IsNullOrWhiteSpace(configuredFrontendBaseUrl))
                {
                    options.FrontendBaseUrl = configuredFrontendBaseUrl;
                }
            })
            .Validate(WebOptions.IsValid, WebOptions.ValidationMessage)
            .ValidateOnStart();

        var healthChecks = builder.Services
            .AddHealthChecks()
            .AddCheck(
                "self",
                () => HealthCheckResult.Healthy(),
                tags: ["live", "ready"]);

        if (!builder.Environment.IsEnvironment("Testing"))
        {
            healthChecks.AddCheck<SqlReadinessHealthCheck>("sql", tags: ["ready"]);
        }
    }
}
