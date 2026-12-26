using System.Net.Mail;
using FundingPlatform.Core.Identity;

namespace FundingPlatform.Application.Authentication;

public sealed partial class AuthenticationService(
    IAuthenticationRepository repository,
    IIdentityCredentials credentials,
    IIdentityEmailSender emailSender,
    IAuthenticationTokens tokens,
    IAccessTokenIssuer accessTokens,
    IAuthenticationAudit audit,
    AuthenticationPolicy policy,
    TimeProvider timeProvider) : IAuthenticationService
{
    private const byte CredentialChangeReason = 3;

    public async Task<LoginResult> LoginAsync(
        LoginInput input,
        ClientRequestContext context,
        CancellationToken cancellationToken)
    {
        var nowUtc = UtcNow();
        if (!IsValidEmail(input.Email) ||
            input.Email.Length > 320 ||
            string.IsNullOrEmpty(input.Password) ||
            input.Password.Length > 128)
        {
            credentials.VerifyDummyPassword(input.Password);
            await audit.WriteAsync(AuthenticationEvent.Login, AuditOutcome.Failure,
                "invalid_credentials", null, context, nowUtc, cancellationToken);
            return new LoginResult(LoginOutcome.InvalidCredentials);
        }

        var normalizedEmail = credentials.NormalizeEmail(input.Email.Trim());
        var user = await repository.FindByNormalizedEmailAsync(normalizedEmail, cancellationToken);
        if (user is null || string.IsNullOrWhiteSpace(user.PasswordHash))
        {
            credentials.VerifyDummyPassword(input.Password);
            await audit.WriteAsync(AuthenticationEvent.Login, AuditOutcome.Failure,
                "invalid_credentials", null, context, nowUtc, cancellationToken);
            return new LoginResult(LoginOutcome.InvalidCredentials);
        }

        if (user.Status is UserStatus.Blocked or UserStatus.Disabled ||
            user.LockoutEndUtc is not null && user.LockoutEndUtc > nowUtc)
        {
            credentials.VerifyDummyPassword(input.Password);
            await audit.WriteAsync(AuthenticationEvent.Login, AuditOutcome.Failure,
                "account_unavailable", user.Id, context, nowUtc, cancellationToken);
            return new LoginResult(LoginOutcome.InvalidCredentials);
        }

        if (!await credentials.VerifyPasswordAsync(user, input.Password))
        {
            _ = await repository.RecordFailedLoginAsync(
                user.Id,
                credentials.MaxFailedAccessAttempts,
                credentials.LockoutDuration,
                nowUtc,
                cancellationToken);
            await audit.WriteAsync(AuthenticationEvent.Login, AuditOutcome.Failure,
                "invalid_credentials", user.Id, context, nowUtc, cancellationToken);
            return new LoginResult(LoginOutcome.InvalidCredentials);
        }

        await repository.RecordSuccessfulLoginAsync(user.Id, nowUtc, cancellationToken);

        if (!user.EmailConfirmed || user.Status == UserStatus.PendingVerification)
        {
            await audit.WriteAsync(AuthenticationEvent.Login, AuditOutcome.Deferred,
                "email_verification_required", user.Id, context, nowUtc, cancellationToken);
            return new LoginResult(LoginOutcome.EmailVerificationRequired);
        }

        if (user.Status != UserStatus.Active)
        {
            await audit.WriteAsync(AuthenticationEvent.Login, AuditOutcome.Failure,
                "account_unavailable", user.Id, context, nowUtc, cancellationToken);
            return new LoginResult(LoginOutcome.InvalidCredentials);
        }

        var roles = await repository.GetRolesAsync(user.Id, cancellationToken);
        var result = await CompletePrimaryAuthenticationAsync(user, roles, context, nowUtc, cancellationToken);
        var reason = result.Outcome switch
        {
            LoginOutcome.MfaSetupRequired => "mfa_setup_required",
            LoginOutcome.MfaRequired => "mfa_required",
            _ => null
        };
        await audit.WriteAsync(AuthenticationEvent.Login,
            result.Outcome == LoginOutcome.Success ? AuditOutcome.Success : AuditOutcome.Deferred,
            reason, user.Id, context, nowUtc, cancellationToken);
        return result;
    }

    private async Task<LoginResult> CompletePrimaryAuthenticationAsync(
        PlatformUser user,
        IReadOnlyCollection<string> roles,
        ClientRequestContext context,
        DateTime nowUtc,
        CancellationToken cancellationToken)
    {
        var requiresMfa = roles.Any(PlatformRoles.RequiresMfa);
        if (requiresMfa && !user.TwoFactorEnabled)
        {
            var setupToken = accessTokens.Issue(user, roles, Guid.NewGuid(), false, "mfa_setup");
            return new LoginResult(LoginOutcome.MfaSetupRequired, MfaSetupToken: setupToken.Token);
        }

        if (user.TwoFactorEnabled)
        {
            var rawChallenge = tokens.GenerateOpaqueToken();
            var expiry = nowUtc.AddMinutes(policy.ChallengeMinutes);
            await repository.CreateMfaChallengeAsync(
                user.Id, user.SecurityVersion, tokens.HashOpaqueToken(rawChallenge),
                expiry, checked((short)policy.MaxMfaAttempts), HashIp(context), nowUtc, cancellationToken);
            return new LoginResult(LoginOutcome.MfaRequired,
                MfaChallengeToken: rawChallenge, MfaChallengeExpiresAtUtc: expiry);
        }

        return await CreateSessionAsync(user, roles, false, context, nowUtc, cancellationToken);
    }

    private byte[]? HashIp(ClientRequestContext context)
    {
        return tokens.HashIpAddress(context.IpAddress);
    }

    private DateTime UtcNow()
    {
        return timeProvider.GetUtcNow().UtcDateTime;
    }

    private static bool IsPlausibleOpaqueToken(string? token)
    {
        return !string.IsNullOrWhiteSpace(token) && token.Length is >= 32 and <= 200;
    }

    private static bool IsValidEmail(string? email)
    {
        return !string.IsNullOrWhiteSpace(email) &&
               MailAddress.TryCreate(email.Trim(), out var parsed) &&
               string.Equals(parsed.Address, email.Trim(), StringComparison.OrdinalIgnoreCase);
    }
}
