using Azure;
using Azure.Communication.Email;
using FundingPlatform.Application.Authentication;
using FundingPlatform.Infrastructure.Identity.Configuration;
using Microsoft.Extensions.Options;

namespace FundingPlatform.Infrastructure.Identity.Email;

public sealed class AzureCommunicationIdentityEmailSender(
    EmailClient emailClient,
    IOptions<EmailOptions> options,
    IOptions<AuthenticationOptions> authentication) : IIdentityEmailSender
{
    private readonly EmailOptions _options = options.Value;
    private readonly SecurityTokenOptions _lifetimes = authentication.Value.SecurityToken;

    public Task SendVerificationAsync(
        string email,
        string displayName,
        string rawToken,
        CancellationToken cancellationToken) =>
        SendAsync(email, IdentityEmailTemplate.Verification(
            displayName, BuildActionUrl("verify-email", rawToken), _lifetimes.VerificationHours),
            cancellationToken);

    public Task SendPasswordResetAsync(
        string email,
        string displayName,
        string rawToken,
        CancellationToken cancellationToken) =>
        SendAsync(email, IdentityEmailTemplate.PasswordReset(
            displayName, BuildActionUrl("reset-password", rawToken), _lifetimes.PasswordResetMinutes),
            cancellationToken);

    private string BuildActionUrl(string route, string rawToken) =>
        $"{_options.FrontendBaseUrl.TrimEnd('/')}/{route}?token={Uri.EscapeDataString(rawToken)}";

    private async Task SendAsync(
        string recipient,
        IdentityEmailTemplate template,
        CancellationToken cancellationToken)
    {
        var content = new EmailContent(template.Subject)
        {
            PlainText = template.PlainText,
            Html = template.Html
        };
        var message = new EmailMessage(_options.FromAddress, recipient, content);
        _ = await emailClient.SendAsync(WaitUntil.Started, message, cancellationToken);
    }
}
