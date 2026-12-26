using FundingPlatform.Application.Matching;
using FundingPlatform.Application.Semantics;
using FundingPlatform.Infrastructure.Configuration;
using FundingPlatform.Infrastructure.Persistence.Matching;
using FundingPlatform.Infrastructure.Persistence.Semantics;
using Microsoft.Extensions.Options;

namespace FundingPlatform.Api.Configuration;

internal static class MatchingServices
{
    public static void AddMatchingServices(this WebApplicationBuilder builder)
    {
        builder.Services.AddScoped<IDiscoveryMatchingRepository, SqlDiscoveryMatchingRepository>();
        builder.Services.AddScoped<DiscoveryMatchingService>();
        builder.Services.AddScoped<IGapRecommendationRepository, SqlGapRecommendationRepository>();
        builder.Services.AddScoped<GapRecommendationService>();
        builder.Services.AddScoped<IProjectMatchingRepository, SqlProjectMatchingRepository>();
        builder.Services.AddScoped<ProjectMatchingService>();
        builder.Services.AddScoped<ISemanticEvaluationRepository, SqlSemanticProcessingRepository>();
        builder.Services.AddScoped<SemanticEvaluationAdministrationService>();
        builder.Services.AddScoped<IAiExplanationAdministrationRepository,
            SqlSemanticProcessingRepository>();
        builder.Services.AddScoped<AiExplanationAdministrationService>();

        builder.Services
            .AddOptions<SemanticOptions>()
            .Bind(builder.Configuration.GetSection(SemanticOptions.SectionName))
            .ValidateOnStart();
        builder.Services.AddSingleton<IValidateOptions<SemanticOptions>, SemanticOptionsValidator>();
        builder.Services.AddSingleton(serviceProvider =>
            serviceProvider.GetRequiredService<IOptions<SemanticOptions>>().Value.ToPolicy());
        builder.Services
            .AddOptions<AiExplanationOptions>()
            .Bind(builder.Configuration.GetSection(AiExplanationOptions.SectionName))
            .ValidateOnStart();
        builder.Services.AddSingleton<IValidateOptions<AiExplanationOptions>,
            AiExplanationOptionsValidator>();
        builder.Services.AddSingleton(serviceProvider =>
            serviceProvider.GetRequiredService<IOptions<AiExplanationOptions>>().Value.ToPolicy());
    }
}
