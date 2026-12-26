using System.Security.Claims;
using System.Threading.RateLimiting;

namespace FundingPlatform.Api.Configuration;

internal static class ApiRateLimits
{
    public static void AddApiRateLimits(this WebApplicationBuilder builder)
    {
        builder.Services.AddRateLimiter(options =>
        {
            options.RejectionStatusCode = StatusCodes.Status429TooManyRequests;

            Limit("auth-login", 10, TimeSpan.FromMinutes(1));
            Limit("auth-registration", 5, TimeSpan.FromMinutes(10));
            Limit("auth-token", 10, TimeSpan.FromMinutes(5));
            Limit("auth-refresh", 30, TimeSpan.FromMinutes(1));
            Limit("organization-write", 20, TimeSpan.FromMinutes(1));
            Limit("contact-write", 5, TimeSpan.FromMinutes(10), byIpOnly: true);
            Limit("billing-write", 5, TimeSpan.FromMinutes(10));
            Limit("payment-webhook", 120, TimeSpan.FromMinutes(1), byIpOnly: true);
            Limit("network-connect-write", 5, TimeSpan.FromMinutes(10));
            Limit("matching-run-create", 5, TimeSpan.FromMinutes(10));
            Limit("organization-funding-read", 120, TimeSpan.FromMinutes(1));
            Limit("marketplace-read", 120, TimeSpan.FromMinutes(1));
            Limit("organization-activity-read", 120, TimeSpan.FromMinutes(1));
            Limit("source-document-create", 5, TimeSpan.FromMinutes(10));
            Limit("source-document-mutation", 30, TimeSpan.FromMinutes(1));
            Limit("project-asset-create", 5, TimeSpan.FromMinutes(10));
            Limit("project-asset-mutation", 30, TimeSpan.FromMinutes(1));
            Limit("project-asset-content", 120, TimeSpan.FromMinutes(1));
            Limit("import-run-create", 10, TimeSpan.FromMinutes(10));
            Limit("semantic-evaluation-create", 2, TimeSpan.FromHours(1));

            void Limit(string policy, int permits, TimeSpan window, bool byIpOnly = false)
            {
                options.AddPolicy(policy, context => RateLimitPartition.GetFixedWindowLimiter(
                    byIpOnly ? IpPartition(context) : GetRateLimitPartition(context),
                    _ => new FixedWindowRateLimiterOptions
                    {
                        PermitLimit = permits,
                        Window = window,
                        QueueLimit = 0,
                        AutoReplenishment = true
                    }));
            }
        });
    }

    private static string GetRateLimitPartition(HttpContext context)
    {
        var subject = context.User.FindFirstValue(ClaimTypes.NameIdentifier)
            ?? context.User.FindFirstValue("sub");
        if (context.User.Identity?.IsAuthenticated == true &&
            Guid.TryParse(subject, out var userPublicId))
        {
            return $"user:{userPublicId:D}";
        }

        return IpPartition(context);
    }

    private static string IpPartition(HttpContext context) =>
        $"ip:{context.Connection.RemoteIpAddress?.ToString() ?? "unknown"}";
}
