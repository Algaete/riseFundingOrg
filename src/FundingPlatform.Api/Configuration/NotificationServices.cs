using Azure.Communication.Email;
using Azure.Core;
using FundingPlatform.Application.Alerts;
using FundingPlatform.Application.Authentication;
using FundingPlatform.Application.Engagement;
using FundingPlatform.Application.Stories;
using FundingPlatform.Infrastructure.Configuration;
using FundingPlatform.Infrastructure.Identity.Configuration;
using FundingPlatform.Infrastructure.Identity.Email;
using FundingPlatform.Infrastructure.Notifications;
using FundingPlatform.Infrastructure.Persistence.Alerts;
using FundingPlatform.Infrastructure.Persistence.Engagement;
using FundingPlatform.Infrastructure.Persistence.Stories;
using Microsoft.Extensions.Options;

namespace FundingPlatform.Api.Configuration;

internal static class NotificationServices
{
    public static void AddNotificationServices(this WebApplicationBuilder builder)
    {
        builder.Services.AddScoped<IStoryRepository, SqlStoryRepository>();
        builder.Services.AddScoped<IInquiryRepository, SqlInquiryRepository>();
        builder.Services.AddScoped<InquiryService>();
        builder.Services.AddSingleton(builder.Configuration.GetSection("Inquiries:Notifications").Get<InquiryNotificationOptions>() ?? new());

        builder.Services.AddScoped<ISavedSearchAlertRepository, SqlSavedSearchAlertRepository>();
        builder.Services.AddScoped<SavedSearchAlertService>();

        builder.Services
            .AddOptions<EmailOptions>()
            .Bind(builder.Configuration.GetSection(EmailOptions.SectionName))
            .Validate(EmailOptions.IsValid, "La configuración Email no es válida.")
            .ValidateOnStart();
        builder.Services
            .AddOptions<AlertOptions>()
            .Bind(builder.Configuration.GetSection(AlertOptions.SectionName))
            .Validate(options => AlertOptions.IsValid(
                options,
                builder.Configuration.GetSection(EmailOptions.SectionName).Get<EmailOptions>() ??
                    new EmailOptions()), "La configuración Alerts no es válida.")
            .ValidateOnStart();
        builder.Services.AddSingleton(serviceProvider =>
        {
            var alerts = serviceProvider.GetRequiredService<IOptions<AlertOptions>>().Value;
            var email = serviceProvider.GetRequiredService<IOptions<EmailOptions>>().Value;
            var policy = alerts.ToPolicy(email);
            policy.EnsureValid();
            return policy;
        });
        builder.Services.AddSingleton<AlertUnsubscribeTokenService>();

        var configuredIdentityEmail = builder.Configuration
            .GetSection(EmailOptions.SectionName)
            .Get<EmailOptions>() ?? new EmailOptions();
        if (configuredIdentityEmail.Enabled)
        {
            builder.Services.AddSingleton(serviceProvider =>
            {
                var emailOptions = serviceProvider.GetRequiredService<IOptions<EmailOptions>>().Value;
                var credential = serviceProvider.GetRequiredService<TokenCredential>();
                return new EmailClient(new Uri(emailOptions.Endpoint), credential);
            });
            builder.Services.AddSingleton<IIdentityEmailSender, AzureCommunicationIdentityEmailSender>();
            builder.Services.AddSingleton<IInquiryTeamNotifier, AzureInquiryTeamNotifier>();
        }
        else
        {
            builder.Services.AddSingleton<IIdentityEmailSender, DisabledIdentityEmailSender>();
            builder.Services.AddSingleton<IInquiryTeamNotifier, DisabledInquiryTeamNotifier>();
        }
    }
}
