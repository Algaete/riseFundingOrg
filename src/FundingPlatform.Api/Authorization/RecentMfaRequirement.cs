using System.Globalization;
using FundingPlatform.Application.Authentication;
using FundingPlatform.Infrastructure.Identity.Configuration;
using Microsoft.AspNetCore.Authorization;
using Microsoft.Extensions.Options;

namespace FundingPlatform.Api.Authorization;

public sealed class RecentMfaRequirement : IAuthorizationRequirement;

public sealed class RecentMfaHandler(
    TimeProvider timeProvider,
    IOptions<AuthenticationOptions> authenticationOptions)
    : AuthorizationHandler<RecentMfaRequirement>
{
    protected override Task HandleRequirementAsync(
        AuthorizationHandlerContext context,
        RecentMfaRequirement requirement)
    {
        var authenticationMethod = context.User.FindFirst("amr")?.Value;
        var authenticationTimeValue = context.User.FindFirst("auth_time")?.Value;
        if (!string.Equals(authenticationMethod, "mfa", StringComparison.Ordinal) ||
            !long.TryParse(
                authenticationTimeValue,
                NumberStyles.None,
                CultureInfo.InvariantCulture,
                out var authenticationTimeSeconds))
        {
            return Task.CompletedTask;
        }

        DateTimeOffset authenticationTime;
        try
        {
            authenticationTime = DateTimeOffset.FromUnixTimeSeconds(authenticationTimeSeconds);
        }
        catch (ArgumentOutOfRangeException)
        {
            return Task.CompletedTask;
        }

        if (AuthenticationPolicy.IsRecentMfa(
                authenticationTime.UtcDateTime,
                timeProvider.GetUtcNow().UtcDateTime,
                authenticationOptions.Value.Mfa.AdminSessionMinutes))
        {
            context.Succeed(requirement);
        }

        return Task.CompletedTask;
    }
}
