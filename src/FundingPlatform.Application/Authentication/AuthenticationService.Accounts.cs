using FundingPlatform.Core.Identity;

namespace FundingPlatform.Application.Authentication;

public sealed partial class AuthenticationService
{
    private const byte VerifyEmailPurpose = 0;
    private const byte ResetPasswordPurpose = 1;

    public async Task<RegistrationResult> RegisterAsync(
        RegistrationInput input,
        ClientRequestContext context,
        CancellationToken cancellationToken)
    {
        var validationFailures = await ValidateRegistrationAsync(input, cancellationToken);
        if (validationFailures.Count > 0)
        {
            return new RegistrationResult(false, validationFailures);
        }

        var nowUtc = UtcNow();
        var normalizedEmail = credentials.NormalizeEmail(input.Email.Trim());
        var rawToken = tokens.GenerateOpaqueToken();
        var user = new PlatformUser
        {
            Email = input.Email.Trim(),
            NormalizedEmail = normalizedEmail,
            DisplayName = input.DisplayName.Trim(),
            SecurityStamp = Guid.NewGuid().ToString("N"),
            SecurityVersion = 1,
            Status = UserStatus.PendingVerification,
            PreferredLocale = input.PreferredLocale.Trim(),
            CreatedAtUtc = nowUtc,
            UpdatedAtUtc = nowUtc
        };
        user.PasswordHash = credentials.HashPassword(user, input.Password);

        var resultCode = await repository.RegisterAsync(
            user,
            tokens.HashOpaqueToken(rawToken),
            nowUtc.AddHours(policy.VerificationHours),
            HashIp(context),
            nowUtc,
            cancellationToken);

        if (resultCode == 0)
        {
            await emailSender.SendVerificationAsync(
                user.Email,
                user.DisplayName,
                rawToken,
                cancellationToken);
            await audit.WriteAsync(AuthenticationEvent.Registration, AuditOutcome.Success,
                null, null, context, nowUtc, cancellationToken);
            return RegistrationResult.GenericAccepted;
        }

        await ResendVerificationInternalAsync(
            normalizedEmail,
            context,
            nowUtc,
            cancellationToken);
        await audit.WriteAsync(AuthenticationEvent.Registration, AuditOutcome.Deferred,
            "generic_existing", null, context, nowUtc, cancellationToken);
        return RegistrationResult.GenericAccepted;
    }

    public async Task<bool> VerifyEmailAsync(
        string token,
        ClientRequestContext context,
        CancellationToken cancellationToken)
    {
        if (!IsPlausibleOpaqueToken(token))
        {
            return false;
        }

        var nowUtc = UtcNow();
        var succeeded = await repository.VerifyEmailAsync(
            tokens.HashOpaqueToken(token),
            nowUtc,
            cancellationToken);
        await audit.WriteAsync(AuthenticationEvent.EmailVerification,
            succeeded ? AuditOutcome.Success : AuditOutcome.Failure,
            succeeded ? null : "invalid_or_expired",
            null,
            context,
            nowUtc,
            cancellationToken);
        return succeeded;
    }

    public Task ResendVerificationAsync(
        string email,
        ClientRequestContext context,
        CancellationToken cancellationToken)
    {
        if (!IsValidEmail(email) || email.Length > 320)
        {
            return Task.CompletedTask;
        }

        return ResendVerificationInternalAsync(
            credentials.NormalizeEmail(email.Trim()),
            context,
            UtcNow(),
            cancellationToken);
    }

    public async Task ForgotPasswordAsync(
        string email,
        ClientRequestContext context,
        CancellationToken cancellationToken)
    {
        if (!IsValidEmail(email) || email.Length > 320)
        {
            return;
        }

        var nowUtc = UtcNow();
        var rawToken = tokens.GenerateOpaqueToken();
        var record = await repository.IssueSecurityTokenAsync(
            credentials.NormalizeEmail(email.Trim()),
            ResetPasswordPurpose,
            tokens.HashOpaqueToken(rawToken),
            nowUtc.AddMinutes(policy.PasswordResetMinutes),
            HashIp(context),
            nowUtc,
            cancellationToken);

        if (record.ResultCode == 0 && record.Email is not null && record.DisplayName is not null)
        {
            await emailSender.SendPasswordResetAsync(
                record.Email,
                record.DisplayName,
                rawToken,
                cancellationToken);
        }

        await audit.WriteAsync(AuthenticationEvent.PasswordRecovery, AuditOutcome.Success,
            "generic", record.UserId, context, nowUtc, cancellationToken);
    }

    public async Task<PasswordResetResult> ResetPasswordAsync(
        ResetPasswordInput input,
        ClientRequestContext context,
        CancellationToken cancellationToken)
    {
        var passwordFailures = await credentials.ValidatePasswordAsync(
            new PlatformUser(),
            input.NewPassword,
            cancellationToken);
        if (passwordFailures.Count > 0)
        {
            return new PasswordResetResult(false, passwordFailures);
        }

        if (!IsPlausibleOpaqueToken(input.Token))
        {
            return new PasswordResetResult(false, []);
        }

        var nowUtc = UtcNow();
        var passwordUser = new PlatformUser();
        var passwordHash = credentials.HashPassword(passwordUser, input.NewPassword);
        var succeeded = await repository.ResetPasswordAsync(
            tokens.HashOpaqueToken(input.Token),
            passwordHash,
            Guid.NewGuid().ToString("N"),
            nowUtc,
            cancellationToken);
        await audit.WriteAsync(AuthenticationEvent.PasswordReset,
            succeeded ? AuditOutcome.Success : AuditOutcome.Failure,
            succeeded ? null : "invalid_or_expired",
            null,
            context,
            nowUtc,
            cancellationToken);
        return new PasswordResetResult(succeeded, []);
    }

    private async Task ResendVerificationInternalAsync(
        string normalizedEmail,
        ClientRequestContext context,
        DateTime nowUtc,
        CancellationToken cancellationToken)
    {
        var rawToken = tokens.GenerateOpaqueToken();
        var record = await repository.IssueSecurityTokenAsync(
            normalizedEmail,
            VerifyEmailPurpose,
            tokens.HashOpaqueToken(rawToken),
            nowUtc.AddHours(policy.VerificationHours),
            HashIp(context),
            nowUtc,
            cancellationToken);

        if (record.ResultCode == 0 && record.Email is not null && record.DisplayName is not null)
        {
            await emailSender.SendVerificationAsync(
                record.Email,
                record.DisplayName,
                rawToken,
                cancellationToken);
        }
    }

    private async Task<IReadOnlyCollection<PasswordValidationFailure>> ValidateRegistrationAsync(
        RegistrationInput input,
        CancellationToken cancellationToken)
    {
        var failures = new List<PasswordValidationFailure>();
        var email = input.Email?.Trim() ?? string.Empty;
        var displayName = input.DisplayName?.Trim() ?? string.Empty;
        var preferredLocale = input.PreferredLocale?.Trim() ?? string.Empty;

        if (!IsValidEmail(email) || email.Length > 320)
        {
            failures.Add(new PasswordValidationFailure("InvalidEmail", "El correo no es válido."));
        }

        if (string.IsNullOrWhiteSpace(displayName) || displayName.Length > 150)
        {
            failures.Add(new PasswordValidationFailure(
                "InvalidDisplayName",
                "El nombre debe contener entre 1 y 150 caracteres."));
        }

        if (string.IsNullOrWhiteSpace(preferredLocale) || preferredLocale.Length > 10)
        {
            failures.Add(new PasswordValidationFailure("InvalidLocale", "El idioma preferido no es válido."));
        }

        var user = new PlatformUser
        {
            Email = email,
            NormalizedEmail = IsValidEmail(email)
                ? credentials.NormalizeEmail(email)
                : string.Empty,
            DisplayName = displayName
        };
        failures.AddRange(await credentials.ValidatePasswordAsync(user, input.Password, cancellationToken));
        return failures;
    }
}
