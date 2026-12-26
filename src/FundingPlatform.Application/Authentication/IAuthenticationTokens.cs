using FundingPlatform.Core.Identity;

namespace FundingPlatform.Application.Authentication;

public interface IAuthenticationTokens
{
    string GenerateOpaqueToken(int byteLength = 32);
    byte[] HashOpaqueToken(string token);
    byte[]? HashIpAddress(string? ipAddress);
    string GenerateRecoveryCode();
    byte[] HashRecoveryCode(string recoveryCode);
}

public interface IAccessTokenIssuer
{
    IssuedAccessToken Issue(
        PlatformUser user,
        IReadOnlyCollection<string> roles,
        Guid jwtId,
        bool mfaAuthenticated,
        string authorizationLevel = "full",
        DateTime? authenticationTimeUtc = null);
}

public sealed record IssuedAccessToken(
    string Token,
    DateTime ExpiresAtUtc,
    Guid JwtId);
