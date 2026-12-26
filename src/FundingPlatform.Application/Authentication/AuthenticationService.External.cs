using FundingPlatform.Core.Identity;

namespace FundingPlatform.Application.Authentication;

public sealed partial class AuthenticationService
{
    public async Task<ExternalIdentityCompletionResult> CompleteExternalIdentityAsync(
        ExternalIdentityInput input,
        ClientRequestContext context,
        CancellationToken cancellationToken)
    {
        if (!IsValidExternalIdentity(input))
        {
            return new ExternalIdentityCompletionResult(ExternalIdentityCompletionOutcome.InvalidIdentity);
        }

        var nowUtc = UtcNow();
        var rawHandoff = tokens.GenerateOpaqueToken();
        var placeholderPassword = tokens.GenerateOpaqueToken(48);
        var placeholderUser = new PlatformUser { Email = input.Email, DisplayName = input.DisplayName };
        var record = await repository.CompleteExternalIdentityAsync(
            NormalizeExternalIdentity(input),
            credentials.NormalizeEmail(input.Email.Trim()),
            credentials.HashPassword(placeholderUser, placeholderPassword),
            Guid.NewGuid().ToString("N"),
            tokens.HashOpaqueToken(rawHandoff),
            nowUtc.AddMinutes(policy.HandoffMinutes),
            HashIp(context),
            context.NormalizedUserAgent(),
            nowUtc,
            cancellationToken);

        var outcome = record.ResultCode switch
        {
            0 or 1 => ExternalIdentityCompletionOutcome.Success,
            2 => ExternalIdentityCompletionOutcome.AccountLinkRequired,
            3 => ExternalIdentityCompletionOutcome.AccountUnavailable,
            _ => ExternalIdentityCompletionOutcome.InvalidIdentity
        };
        await audit.WriteAsync(AuthenticationEvent.ExternalIdentity,
            outcome == ExternalIdentityCompletionOutcome.Success ? AuditOutcome.Success : AuditOutcome.Deferred,
            outcome.ToString().ToLowerInvariant(), record.UserId, context, nowUtc, cancellationToken);
        return new ExternalIdentityCompletionResult(
            outcome,
            outcome == ExternalIdentityCompletionOutcome.Success ? rawHandoff : null);
    }

    public async Task<ExternalIdentityLinkOutcome> LinkExternalIdentityAsync(
        Guid publicUserId,
        ExternalIdentityInput input,
        ClientRequestContext context,
        CancellationToken cancellationToken)
    {
        if (!IsValidExternalIdentity(input)) return ExternalIdentityLinkOutcome.InvalidIdentity;
        var nowUtc = UtcNow();
        var record = await repository.LinkExternalIdentityAsync(
            publicUserId,
            NormalizeExternalIdentity(input),
            nowUtc,
            cancellationToken);
        var outcome = record.ResultCode switch
        {
            0 => ExternalIdentityLinkOutcome.Success,
            1 => ExternalIdentityLinkOutcome.IdentityAlreadyLinked,
            2 => ExternalIdentityLinkOutcome.ProviderAlreadyLinked,
            3 => ExternalIdentityLinkOutcome.AccountUnavailable,
            4 => ExternalIdentityLinkOutcome.AlreadyLinkedToCurrentAccount,
            _ => ExternalIdentityLinkOutcome.InvalidIdentity
        };
        var accepted = outcome is ExternalIdentityLinkOutcome.Success or
            ExternalIdentityLinkOutcome.AlreadyLinkedToCurrentAccount;
        await audit.WriteAsync(AuthenticationEvent.ExternalIdentity,
            accepted ? AuditOutcome.Success : AuditOutcome.Deferred,
            $"link_{outcome.ToString().ToLowerInvariant()}", record.UserId, context, nowUtc, cancellationToken);
        return outcome;
    }

    public async Task<LoginResult> ExchangeExternalHandoffAsync(
        string handoffCode,
        ClientRequestContext context,
        CancellationToken cancellationToken)
    {
        if (!IsPlausibleOpaqueToken(handoffCode)) return new LoginResult(LoginOutcome.InvalidCredentials);
        var nowUtc = UtcNow();
        var record = await repository.ConsumeExternalHandoffAsync(
            tokens.HashOpaqueToken(handoffCode), nowUtc, cancellationToken);
        if (record.ResultCode != 0 || record.UserId is null)
        {
            await audit.WriteAsync(AuthenticationEvent.ExternalIdentity, AuditOutcome.Failure,
                "invalid_external_handoff", record.UserId, context, nowUtc, cancellationToken);
            return new LoginResult(LoginOutcome.InvalidCredentials);
        }

        var user = await repository.FindByIdAsync(record.UserId.Value, cancellationToken);
        if (user is null || user.Status != UserStatus.Active)
            return new LoginResult(LoginOutcome.InvalidCredentials);

        await repository.RecordSuccessfulLoginAsync(user.Id, nowUtc, cancellationToken);
        var roles = await repository.GetRolesAsync(user.Id, cancellationToken);
        var result = await CompletePrimaryAuthenticationAsync(user, roles, context, nowUtc, cancellationToken);
        await audit.WriteAsync(AuthenticationEvent.ExternalIdentity,
            result.Outcome == LoginOutcome.Success ? AuditOutcome.Success : AuditOutcome.Deferred,
            "external_exchange", user.Id, context, nowUtc, cancellationToken);
        return result;
    }

    private static ExternalIdentityInput NormalizeExternalIdentity(ExternalIdentityInput input) =>
        input with
        {
            Provider = input.Provider.Trim().ToLowerInvariant(),
            Issuer = input.Issuer.Trim(),
            Subject = input.Subject.Trim(),
            Email = input.Email.Trim(),
            DisplayName = input.DisplayName.Trim()
        };

    private bool IsValidExternalIdentity(ExternalIdentityInput input)
    {
        if (!credentials.SupportsExternalIssuer(input.Provider, input.Issuer))
            return false;
        return input.Subject.Length is > 0 and <= 255 && IsValidEmail(input.Email) && input.Email.Length <= 320 &&
               !string.IsNullOrWhiteSpace(input.DisplayName) && input.DisplayName.Length <= 150;
    }
}
