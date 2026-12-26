using FundingPlatform.Application.Authentication;
using FundingPlatform.Infrastructure.Identity.Persistence;
using Microsoft.Extensions.Logging;

namespace FundingPlatform.Infrastructure.Identity;

public sealed class AuthenticationAudit(
    SqlAuthenticationRepository repository,
    IAuthenticationTokens tokens,
    ILogger<AuthenticationAudit> logger) : IAuthenticationAudit
{
    public async Task WriteAsync(
        AuthenticationEvent eventType,
        AuditOutcome outcome,
        string? reasonCode,
        long? userId,
        ClientRequestContext context,
        DateTime nowUtc,
        CancellationToken cancellationToken)
    {
        try
        {
            await repository.WriteAuthenticationEventAsync(
                userId,
                (byte)eventType,
                (byte)outcome,
                reasonCode,
                tokens.HashIpAddress(context.IpAddress),
                context.NormalizedUserAgent(),
                context.CorrelationId,
                nowUtc,
                cancellationToken);
        }
        catch (AuthenticationDataException exception)
        {
            logger.LogWarning(
                "Authentication audit persistence failed. Operation={Operation} SqlError={SqlError}",
                exception.Operation,
                exception.SqlErrorNumber);
        }
    }
}
