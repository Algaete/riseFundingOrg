using FundingPlatform.Core.Identity;

namespace FundingPlatform.Application.Authentication;

public interface IIdentityCredentials
{
    int MaxFailedAccessAttempts { get; }
    TimeSpan LockoutDuration { get; }

    string NormalizeEmail(string email);
    string HashPassword(PlatformUser user, string password);
    void VerifyDummyPassword(string? password);
    Task<bool> VerifyPasswordAsync(PlatformUser user, string password);

    Task<IReadOnlyCollection<PasswordValidationFailure>> ValidatePasswordAsync(
        PlatformUser user,
        string password,
        CancellationToken cancellationToken);

    Task<string> InitializeAuthenticatorAsync(PlatformUser user);
    Task<bool> VerifyAuthenticatorAsync(PlatformUser user, string code);
    bool SupportsExternalIssuer(string provider, string issuer);
}
