using FundingPlatform.Application.Authentication;
using FundingPlatform.Core.Identity;
using FundingPlatform.Infrastructure.Identity.Configuration;
using FundingPlatform.Infrastructure.Identity.Cryptography;
using Microsoft.AspNetCore.Identity;
using Microsoft.Extensions.Options;

namespace FundingPlatform.Infrastructure.Identity;

public sealed class IdentityCredentials(
    UserManager<PlatformUser> userManager,
    IPasswordHasher<PlatformUser> passwordHasher,
    IOptions<AuthenticationOptions> options) : IIdentityCredentials
{
    private readonly string _dummyPasswordHash = passwordHasher.HashPassword(
        new PlatformUser(), SecureTokenGenerator.GenerateOpaqueToken());

    public int MaxFailedAccessAttempts => userManager.Options.Lockout.MaxFailedAccessAttempts;
    public TimeSpan LockoutDuration => userManager.Options.Lockout.DefaultLockoutTimeSpan;

    public string NormalizeEmail(string email) => userManager.NormalizeEmail(email);

    public string HashPassword(PlatformUser user, string password) =>
        passwordHasher.HashPassword(user, password);

    public void VerifyDummyPassword(string? password)
    {
        var boundedPassword = password is { Length: <= 128 } ? password : string.Empty;
        _ = passwordHasher.VerifyHashedPassword(
            new PlatformUser(),
            _dummyPasswordHash,
            boundedPassword);
    }

    public async Task<bool> VerifyPasswordAsync(PlatformUser user, string password)
    {
        var result = passwordHasher.VerifyHashedPassword(user, user.PasswordHash!, password);
        if (result == PasswordVerificationResult.SuccessRehashNeeded)
        {
            user.PasswordHash = passwordHasher.HashPassword(user, password);
            _ = await userManager.UpdateAsync(user);
        }

        return result is PasswordVerificationResult.Success or PasswordVerificationResult.SuccessRehashNeeded;
    }

    public async Task<IReadOnlyCollection<PasswordValidationFailure>> ValidatePasswordAsync(
        PlatformUser user,
        string password,
        CancellationToken cancellationToken)
    {
        if (password is null || password.Length > 128)
        {
            return
            [
                new PasswordValidationFailure(
                    "PasswordTooLong",
                    "La contraseña no puede superar 128 caracteres.")
            ];
        }

        var failures = new List<PasswordValidationFailure>();
        foreach (var validator in userManager.PasswordValidators)
        {
            var result = await validator.ValidateAsync(userManager, user, password);
            if (!result.Succeeded)
            {
                failures.AddRange(result.Errors.Select(error =>
                    new PasswordValidationFailure(error.Code, error.Description)));
            }
        }

        cancellationToken.ThrowIfCancellationRequested();
        return failures;
    }

    public async Task<string> InitializeAuthenticatorAsync(PlatformUser user)
    {
        var resetResult = await userManager.ResetAuthenticatorKeyAsync(user);
        if (!resetResult.Succeeded)
        {
            throw new InvalidOperationException("The authenticator key could not be initialized.");
        }

        var sharedKey = await userManager.GetAuthenticatorKeyAsync(user);
        if (string.IsNullOrWhiteSpace(sharedKey))
        {
            throw new InvalidOperationException("The authenticator key could not be loaded.");
        }
        return sharedKey;
    }

    public Task<bool> VerifyAuthenticatorAsync(PlatformUser user, string code) =>
        userManager.VerifyTwoFactorTokenAsync(user, TokenOptions.DefaultAuthenticatorProvider, code);

    public bool SupportsExternalIssuer(string provider, string issuer) =>
        options.Value.External.Entra.Enabled &&
        string.Equals(provider, "entra", StringComparison.OrdinalIgnoreCase) &&
        EntraAuthenticationOptions.IsSupportedTokenIssuer(issuer);
}
