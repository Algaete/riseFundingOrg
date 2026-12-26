using FundingPlatform.Application.Billing;
using FundingPlatform.Infrastructure.Billing;
using FundingPlatform.Infrastructure.Configuration;
using FundingPlatform.Infrastructure.Persistence.Billing;
using Microsoft.Extensions.Options;

namespace FundingPlatform.Api.Configuration;

internal static class BillingServices
{
    public static void AddBillingServices(this WebApplicationBuilder builder)
    {
        builder.Services.AddScoped<IBillingRepository, SqlBillingRepository>();
        builder.Services.AddScoped<BillingService>();
        builder.Services.AddScoped<PaymentWebhookIngressService>();

        builder.Services
            .AddOptions<BillingOptions>()
            .Bind(builder.Configuration.GetSection(BillingOptions.SectionName))
            .Validate(options => BillingOptions.IsValid(options, builder.Environment.EnvironmentName),
                "La configuración Billing no es válida o no está restringida a sandbox.")
            .ValidateOnStart();
        builder.Services.AddSingleton(serviceProvider =>
            serviceProvider.GetRequiredService<IOptions<BillingOptions>>().Value);
        builder.Services.AddSingleton(serviceProvider =>
            serviceProvider.GetRequiredService<IOptions<BillingOptions>>().Value.ToPolicy());
        builder.Services.AddSingleton<IPaymentWebhookVerifier, MercadoPagoWebhookVerifier>();
        builder.Services.AddHttpClient<MercadoPagoPaymentGateway>((serviceProvider, client) =>
        {
            var options = serviceProvider.GetRequiredService<IOptions<BillingOptions>>().Value;
            client.BaseAddress = new Uri(options.ApiBaseUri);
            client.Timeout = TimeSpan.FromSeconds(options.TimeoutSeconds);
        });
        builder.Services.AddScoped<DevelopmentPaymentGateway>();
        builder.Services.AddScoped<IPaymentGateway>(serviceProvider =>
        {
            var options = serviceProvider.GetRequiredService<IOptions<BillingOptions>>().Value;
            return options.GatewayMode == "DevelopmentFake"
                ? serviceProvider.GetRequiredService<DevelopmentPaymentGateway>()
                : serviceProvider.GetRequiredService<MercadoPagoPaymentGateway>();
        });
    }
}
