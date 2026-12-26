using FundingPlatform.Application.FundingOpportunities;
using FundingPlatform.Application.Imports;
using FundingPlatform.Infrastructure.Configuration;
using FundingPlatform.Infrastructure.FundingOpportunities;
using FundingPlatform.Infrastructure.Persistence.FundingOpportunities;
using FundingPlatform.Infrastructure.Persistence.Imports;
using FundingPlatform.Infrastructure.Persistence.Sql;

namespace FundingPlatform.Api.Configuration;

internal static class FundingServices
{
    public static void AddFundingServices(this WebApplicationBuilder builder)
    {
        builder.Services.AddScoped<IFundingOpportunityRepository, SqlFundingOpportunityRepository>();
        builder.Services.AddScoped<FundingOpportunityCatalogService>();
        builder.Services.AddScoped<IFundingDiscoveryRepository, SqlFundingDiscoveryRepository>();
        builder.Services.AddSingleton(new FundingTranslationOptions
        {
            Enabled = builder.Configuration.GetValue<bool>("FundingTranslations:Enabled")
        });
        builder.Services.AddScoped<IFundingTranslationRepository, SqlFundingTranslationRepository>();
        builder.Services.AddScoped<FundingTranslationService>();

        builder.Services.AddSingleton(builder.Configuration.GetSection("FundingTranslations:Generation")
            .Get<FundingTranslationGenerationOptions>() ?? new());
        builder.Services.AddSingleton(builder.Configuration.GetSection("FundingTranslations:Generation")
            .Get<FundingTranslationProviderOptions>() ?? new());
        builder.Services.AddScoped<IFundingTranslationGenerationRepository, SqlFundingTranslationGenerationRepository>();
        builder.Services.AddScoped<FundingTranslationGenerationService>();
        builder.Services.AddHttpClient<IFundingTranslationGenerator, OpenAiFundingTranslationGenerator>(client =>
            client.Timeout = TimeSpan.FromSeconds(125))
            .ConfigurePrimaryHttpMessageHandler(() => new HttpClientHandler { AllowAutoRedirect = false, UseCookies = false });
        builder.Services.AddScoped<IFundingOpportunityWorkspaceRepository,
            SqlFundingOpportunityWorkspaceRepository>();
        builder.Services.AddScoped<FundingOpportunityWorkspaceService>();

        builder.Services.AddScoped<IFunderRepository, SqlFunderRepository>();
        builder.Services.AddScoped<FunderEditorialService>();
        builder.Services.AddKeyedScoped<FunderEditorialService>("funder-workspace", (services, _) =>
            new FunderEditorialService(new SqlFunderRepository(
                services.GetRequiredService<ISqlConnectionFactory>(), ownerWorkspace: true)));
        builder.Services.AddKeyedScoped<FundingOpportunityEditorialService>("funder-workspace", (services, _) =>
            new FundingOpportunityEditorialService(
                new SqlFundingOpportunityEditorialRepository(
                    services.GetRequiredService<ISqlConnectionFactory>(), ownerWorkspace: true),
                services.GetRequiredService<TimeProvider>()));
        builder.Services.AddScoped<IFunderWorkspaceSourceRepository, SqlFunderWorkspaceSourceRepository>();

        builder.Services.AddScoped<IFundingOpportunityEditorialRepository,
            SqlFundingOpportunityEditorialRepository>();
        builder.Services.AddScoped<FundingOpportunityEditorialService>();
        var editorialCapture = builder.Configuration.GetSection("EditorialCapture").Get<EditorialCaptureOptions>() ?? new();
        if (editorialCapture.Enabled &&
            (!AzureEditorialCaptureStore.ValidEndpoint(editorialCapture.BlobServiceUri, "blob") ||
             !AzureEditorialCaptureStore.ValidEndpoint(editorialCapture.QueueServiceUri, "queue") ||
             !Guid.TryParse(editorialCapture.ManagedIdentityClientId, out _) ||
             editorialCapture.MaximumRunUsd != 0.10m || editorialCapture.MonthlyBudgetUsd != 1m ||
             editorialCapture.DailyCaptureLimit is < 1 or > 20 || editorialCapture.ApprovalExpiresAtUtc is null))
            throw new InvalidOperationException("EditorialCapture configuration is invalid.");
        builder.Services.AddSingleton(editorialCapture);
        builder.Services.AddSingleton<IEditorialCaptureStore, AzureEditorialCaptureStore>();
        builder.Services.AddScoped<EditorialCaptureService>();

        builder.Services.AddScoped<IFundingDuplicateReviewRepository,
            SqlFundingDuplicateReviewRepository>();
        builder.Services.AddScoped<FundingDuplicateReviewService>();
        builder.Services.AddScoped<IFundingSourceAdminRepository, SqlFundingSourceAdminRepository>();
        builder.Services.AddScoped<FundingSourceAdminService>();
        builder.Services.AddSingleton(ImportDispatchConfiguration.Resolve(
            builder.Configuration, builder.Environment.IsDevelopment()));
        builder.Services.AddSingleton<IImportRunActivation, FundingPlatform.Infrastructure.Imports.AzureImportRunActivation>();
        builder.Services.AddScoped<ImportRunService>();
        builder.Services.AddScoped(serviceProvider => new OnDemandImportRunService(
            serviceProvider.GetRequiredService<ImportRunService>(),
            serviceProvider.GetRequiredService<IImportRunActivation>()));
        builder.Services.AddScoped<IImportRunService>(serviceProvider =>
            serviceProvider.GetRequiredService<OnDemandImportRunService>());
        builder.Services.AddScoped<IImportRunDispatchService>(serviceProvider =>
            serviceProvider.GetRequiredService<OnDemandImportRunService>());
        builder.Services.AddScoped<IImportRunRepository, SqlImportRunRepository>();
    }
}
