using Azure.Core;
using Azure.Storage.Blobs;
using FundingPlatform.Application.ProjectAssets;
using FundingPlatform.Application.SourceDocuments;
using FundingPlatform.ImageProcessing.ProjectAssets;
using FundingPlatform.Infrastructure.Persistence.ProjectAssets;
using FundingPlatform.Infrastructure.Persistence.SourceDocuments;
using FundingPlatform.Infrastructure.ProjectAssets.Configuration;
using FundingPlatform.Infrastructure.ProjectAssets.Cryptography;
using FundingPlatform.Infrastructure.ProjectAssets.Inspection;
using FundingPlatform.Infrastructure.ProjectAssets.Scanning;
using FundingPlatform.Infrastructure.ProjectAssets.Storage;
using FundingPlatform.Infrastructure.SourceDocuments.Configuration;
using FundingPlatform.Infrastructure.SourceDocuments.Cryptography;
using FundingPlatform.Infrastructure.SourceDocuments.Inspection;
using FundingPlatform.Infrastructure.SourceDocuments.Scanning;
using FundingPlatform.Infrastructure.SourceDocuments.Storage;
using Microsoft.Extensions.Options;

namespace FundingPlatform.Api.Configuration;

internal static class DocumentServices
{
    public static void AddDocumentServices(this WebApplicationBuilder builder)
    {
        var projectAssetImageSanitizationProbe = new ProjectAssetImageSanitizationProbe();
        builder.Services.AddScoped<IProjectAssetRepository, SqlProjectAssetRepository>();
        builder.Services.AddScoped<ProjectAssetService>();
        builder.Services.AddSingleton<IProjectAssetCompletionTokenService,
            ProjectAssetCompletionTokenService>();
        builder.Services.AddSingleton<IProjectAssetContentInspector,
            StreamingProjectAssetContentInspector>();
        builder.Services.AddSingleton<IProjectAssetScanner, ConfiguredProjectAssetScanner>();
        builder.Services.AddSingleton<IProjectAssetBlobStore, AzureProjectAssetBlobStore>();
        builder.Services.AddSingleton<IProjectAssetTrustedContentPromoter,
            ProjectAssetTrustedContentPromoter>();
        builder.Services.AddSingleton<IProjectAssetImageSanitizationProbe>(
            projectAssetImageSanitizationProbe);

        builder.Services
            .AddOptions<ProjectAssetOptions>()
            .Bind(builder.Configuration.GetSection(ProjectAssetOptions.SectionName))
            .Validate(
                options => ProjectAssetOptions.IsValid(options, builder.Environment.EnvironmentName) &&
                           (!options.Enabled ||
                            !string.Equals(options.ScanMode, "DevelopmentFake",
                                StringComparison.OrdinalIgnoreCase) ||
                            !string.Equals(options.DevelopmentFakeResult, "Clean",
                                StringComparison.OrdinalIgnoreCase) ||
                            projectAssetImageSanitizationProbe.IsAvailable()),
                "La configuración ProjectAssets no es válida o el sanitizador de imágenes no " +
                "está disponible para un resultado DevelopmentFake limpio.")
            .ValidateOnStart();
        builder.Services.AddSingleton(serviceProvider =>
            serviceProvider.GetRequiredService<IOptions<ProjectAssetOptions>>().Value.ToPolicy());

        builder.Services.AddScoped<ISourceDocumentRepository, SqlSourceDocumentRepository>();
        builder.Services.AddScoped<ISourceDocumentExtractionRepository,
            SqlSourceDocumentExtractionRepository>();
        builder.Services.AddScoped<SourceDocumentService>();
        builder.Services.AddScoped<SourceDocumentExtractionAdminService>();
        builder.Services.AddSingleton<ISourceDocumentCompletionTokenService,
            SourceDocumentCompletionTokenService>();
        builder.Services.AddSingleton<ISourceDocumentContentInspector, StreamingPdfContentInspector>();
        builder.Services.AddSingleton<ISourceDocumentScanner, ConfiguredSourceDocumentScanner>();
        builder.Services.AddSingleton<ISourceDocumentBlobStore, AzureSourceDocumentBlobStore>();

        builder.Services
            .AddOptions<SourceDocumentOptions>()
            .Bind(builder.Configuration.GetSection(SourceDocumentOptions.SectionName))
            .Validate(
                options => SourceDocumentOptions.IsValid(options, builder.Environment.EnvironmentName),
                "La configuración SourceDocuments no es válida.")
            .ValidateOnStart();
        builder.Services
            .AddOptions<SourceDocumentExtractionOptions>()
            .Bind(builder.Configuration.GetSection(SourceDocumentExtractionOptions.SectionName))
            .ValidateOnStart();
        builder.Services.AddSingleton<IValidateOptions<SourceDocumentExtractionOptions>,
            SourceDocumentExtractionOptionsValidator>();
        builder.Services.AddSingleton(serviceProvider =>
            serviceProvider.GetRequiredService<IOptions<SourceDocumentOptions>>().Value.ToPolicy());
        builder.Services.AddSingleton(serviceProvider =>
            serviceProvider.GetRequiredService<IOptions<SourceDocumentExtractionOptions>>().Value.ToPolicy());

        builder.Services.AddSingleton(serviceProvider =>
        {
            var options = serviceProvider.GetRequiredService<IOptions<SourceDocumentOptions>>().Value;
            var credential = serviceProvider.GetRequiredService<TokenCredential>();
            return new BlobServiceClient(new Uri(options.BlobServiceUri), credential);
        });
    }
}
