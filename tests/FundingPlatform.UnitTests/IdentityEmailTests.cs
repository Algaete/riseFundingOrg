using Azure;
using Azure.Communication.Email;
using FundingPlatform.Infrastructure.Identity.Configuration;
using FundingPlatform.Infrastructure.Identity.Email;
using Microsoft.Extensions.Options;

namespace FundingPlatform.UnitTests;

public sealed class IdentityEmailTests
{
    [Theory]
    [InlineData(true, 1, 30, "1 hora", "verify-email", "Confirmar mi cuenta")]
    [InlineData(true, 24, 30, "24 horas", "verify-email", "Confirmar mi cuenta")]
    [InlineData(false, 24, 30, "30 minutos", "reset-password", "Crear nueva contraseña")]
    [InlineData(false, 12, 15, "15 minutos", "reset-password", "Crear nueva contraseña")]
    public async Task Uses_the_configured_lifetime_and_links_in_both_formats(
        bool verify, int hours, int minutes, string lifetime, string route, string label)
    {
        var sink = new TestEmailClient();
        var sender = new AzureCommunicationIdentityEmailSender(sink, Options.Create(new EmailOptions
        {
            FromAddress = "noreply@example.invalid",
            FrontendBaseUrl = "https://pilot.example.invalid/"
        }), Options.Create(new AuthenticationOptions
        {
            SecurityToken = new SecurityTokenOptions { VerificationHours = hours, PasswordResetMinutes = minutes }
        }));
        const string name = "Ana <img> & ONG";
        const string token = "test+only/?=";
        const string recipient = "member@example.invalid";
        if (verify)
            await sender.SendVerificationAsync(recipient, name, token, default);
        else
            await sender.SendPasswordResetAsync(recipient, name, token, default);

        var message = Assert.Single(sink.Messages);
        Assert.Equal(recipient, Assert.Single(message.Recipients.To).Address);
        var url = $"https://pilot.example.invalid/{route}?token=test%2Bonly%2F%3F%3D";
        var html = message.Content.Html;
        var plain = message.Content.PlainText;
        Assert.Contains("Ana &lt;img&gt; &amp; ONG", html);
        Assert.DoesNotContain("<img", html);
        Assert.Contains(name, plain);
        Assert.Equal(2, html.Split($"href=\"{url}\"").Length - 1);
        Assert.Contains(url, plain);
        Assert.DoesNotContain(token, message.Content.Subject);
        foreach (var format in new[] { plain, System.Net.WebUtility.HtmlDecode(html) })
        {
            Assert.Contains($"Válido durante {lifetime}.", format);
            Assert.Contains("un solo uso", format);
            Assert.Contains(label, format);
            Assert.Contains(verify ? "Verificar mi correo" : "Si no pediste este cambio", format);
        }
    }

    private sealed class TestEmailClient : EmailClient
    {
        public List<EmailMessage> Messages { get; } = [];

        public override Task<EmailSendOperation> SendAsync(
            WaitUntil waitUntil, EmailMessage message, CancellationToken cancellationToken = default)
        {
            Messages.Add(message);
            return Task.FromResult<EmailSendOperation>(null!);
        }
    }
}
