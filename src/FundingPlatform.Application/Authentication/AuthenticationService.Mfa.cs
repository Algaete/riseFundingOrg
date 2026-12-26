using FundingPlatform.Core.Identity;

namespace FundingPlatform.Application.Authentication;

public sealed partial class AuthenticationService
{
    public async Task<LoginResult> CompleteMfaChallengeAsync(
        MfaChallengeInput input,
        ClientRequestContext context,
        CancellationToken cancellationToken)
    {
        if (!IsPlausibleOpaqueToken(input.ChallengeToken) ||
            string.IsNullOrWhiteSpace(input.Code) ||
            input.Code.Length > 64)
        {
            return new LoginResult(LoginOutcome.InvalidCredentials);
        }

        var nowUtc = UtcNow();
        var challenge = await repository.GetMfaChallengeAsync(
            tokens.HashOpaqueToken(input.ChallengeToken),
            cancellationToken);
        if (challenge is null ||
            challenge.ConsumedAtUtc is not null ||
            challenge.ExpiresAtUtc <= nowUtc ||
            challenge.AttemptCount >= challenge.MaxAttempts)
        {
            return new LoginResult(LoginOutcome.InvalidCredentials);
        }

        var user = await repository.FindByIdAsync(challenge.UserId, cancellationToken);
        if (user is null ||
            user.Status != UserStatus.Active ||
            user.SecurityVersion != challenge.SecurityVersion ||
            !user.TwoFactorEnabled)
        {
            return new LoginResult(LoginOutcome.InvalidCredentials);
        }

        var normalizedCode = input.Code.Replace(" ", string.Empty, StringComparison.Ordinal)
            .Trim();
        var succeeded = normalizedCode.Length == 6 && normalizedCode.All(char.IsDigit)
            ? await credentials.VerifyAuthenticatorAsync(user, normalizedCode)
            : await repository.TryConsumeRecoveryCodeAsync(
                user.Id,
                policy.RecoveryCodePepperVersion,
                tokens.HashRecoveryCode(normalizedCode),
                nowUtc,
                cancellationToken);

        var attemptRecorded = await repository.CompleteMfaChallengeAttemptAsync(
            challenge.Id,
            succeeded,
            nowUtc,
            cancellationToken);
        if (!succeeded || !attemptRecorded)
        {
            await audit.WriteAsync(AuthenticationEvent.MfaChallenge, AuditOutcome.Failure,
                "invalid_mfa_code", user.Id, context, nowUtc, cancellationToken);
            return new LoginResult(LoginOutcome.InvalidCredentials);
        }

        var roles = await repository.GetRolesAsync(user.Id, cancellationToken);
        var result = await CreateSessionAsync(
            user,
            roles,
            true,
            context,
            nowUtc,
            cancellationToken);
        await audit.WriteAsync(AuthenticationEvent.MfaChallenge, AuditOutcome.Success,
            null, user.Id, context, nowUtc, cancellationToken);
        return result;
    }

    public async Task<MfaSetupResult> BeginMfaSetupAsync(
        Guid publicUserId,
        CancellationToken cancellationToken)
    {
        var user = await RequireActiveUserAsync(publicUserId, cancellationToken);
        var sharedKey = await credentials.InitializeAuthenticatorAsync(user);
        var issuer = Uri.EscapeDataString("FundingPlatform");
        var account = Uri.EscapeDataString(user.Email);
        var uri = $"otpauth://totp/{issuer}:{account}?secret={sharedKey}&issuer={issuer}&digits=6";
        return new MfaSetupResult(sharedKey, uri);
    }

    public async Task<MfaConfirmationResult?> ConfirmMfaSetupAsync(
        Guid publicUserId,
        string code,
        CancellationToken cancellationToken)
    {
        var user = await RequireActiveUserAsync(publicUserId, cancellationToken);
        if (string.IsNullOrWhiteSpace(code) || code.Length > 32)
        {
            return null;
        }

        var normalizedCode = code.Replace(" ", string.Empty, StringComparison.Ordinal).Trim();
        if (normalizedCode.Length != 6 ||
            !normalizedCode.All(char.IsDigit) ||
            !await credentials.VerifyAuthenticatorAsync(user, normalizedCode))
        {
            return null;
        }

        var nowUtc = UtcNow();
        var recoveryCodes = Enumerable.Range(0, policy.RecoveryCodeCount)
            .Select(_ => tokens.GenerateRecoveryCode())
            .ToArray();
        await repository.MarkMfaConfirmedAsync(user.Id, nowUtc, cancellationToken);
        await repository.ReplaceRecoveryCodesAsync(
            user.Id,
            policy.RecoveryCodePepperVersion,
            recoveryCodes.Select(tokens.HashRecoveryCode).ToArray(),
            nowUtc,
            cancellationToken);
        await repository.InvalidateSessionsAsync(
            user.Id,
            Guid.NewGuid().ToString("N"),
            CredentialChangeReason,
            nowUtc,
            cancellationToken);
        return new MfaConfirmationResult(recoveryCodes);
    }

    private async Task<PlatformUser> RequireActiveUserAsync(
        Guid publicUserId,
        CancellationToken cancellationToken)
    {
        var user = await repository.FindByPublicIdAsync(publicUserId, cancellationToken);
        return user is { Status: UserStatus.Active }
            ? user
            : throw new InvalidOperationException("The authenticated account is unavailable.");
    }
}
