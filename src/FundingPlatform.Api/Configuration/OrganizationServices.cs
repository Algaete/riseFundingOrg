using FundingPlatform.Application.Administration;
using FundingPlatform.Application.Applications;
using FundingPlatform.Application.Authentication;
using FundingPlatform.Application.Collaboration;
using FundingPlatform.Application.Marketplace;
using FundingPlatform.Application.Networking;
using FundingPlatform.Application.Organizations;
using FundingPlatform.Application.Projects;
using FundingPlatform.Infrastructure.Identity;
using FundingPlatform.Infrastructure.Persistence.Administration;
using FundingPlatform.Infrastructure.Persistence.Applications;
using FundingPlatform.Infrastructure.Persistence.Collaboration;
using FundingPlatform.Infrastructure.Persistence.Marketplace;
using FundingPlatform.Infrastructure.Persistence.Networking;
using FundingPlatform.Infrastructure.Persistence.Organizations;
using FundingPlatform.Infrastructure.Persistence.Projects;

namespace FundingPlatform.Api.Configuration;

internal static class OrganizationServices
{
    public static void AddOrganizationServices(this WebApplicationBuilder builder)
    {
        builder.Services.AddScoped<IOrganizationRepository, SqlOrganizationRepository>();
        builder.Services.AddScoped<OrganizationProfileService>();
        builder.Services.AddScoped<IOrganizationVerificationRepository, SqlOrganizationVerificationRepository>();
        builder.Services.AddScoped<OrganizationVerificationService>();
        builder.Services.AddScoped<IProjectRepository, SqlProjectRepository>();
        builder.Services.AddScoped<ProjectService>();
        builder.Services.AddScoped<ProjectWorkflowService>();

        builder.Services.AddScoped<IMarketplaceRepository, SqlMarketplaceRepository>();
        builder.Services.AddScoped<IProjectMapRepository, SqlProjectMapRepository>();
        builder.Services.AddScoped<ProjectMapService>();
        builder.Services.AddScoped<MarketplaceService>();
        builder.Services.AddScoped<IFundingApplicationRepository, SqlFundingApplicationRepository>();
        builder.Services.AddScoped<FundingApplicationService>();
        builder.Services.AddScoped<INetworkingRepository, SqlNetworkingRepository>();
        builder.Services.AddScoped<NetworkingService>();

        builder.Services.AddScoped<IProfessionalProfileRepository, SqlProfessionalProfileRepository>();
        builder.Services.AddScoped<IConsortiumRepository, SqlConsortiumRepository>();
        builder.Services.AddScoped<ProfessionalProfileService>();
        builder.Services.AddScoped<ConsortiumService>();

        builder.Services.AddScoped<IAdminUserDirectoryRepository, SqlAdminUserDirectoryRepository>();
        builder.Services.AddScoped<AdminUserDirectoryService>();
        builder.Services.AddScoped<IAdminOperationsRepository, SqlAdminOperationsRepository>();
        builder.Services.AddScoped<AdminOperationsService>();
    }
}
