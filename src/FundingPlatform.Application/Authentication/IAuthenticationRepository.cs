using FundingPlatform.Core.Identity;

namespace FundingPlatform.Application.Authentication;

public interface IAuthenticationRepository
{
    Task<byte> RegisterAsync(
        PlatformUser user,
        byte[] verificationTokenHash,
        DateTime verificationExpiresAtUtc,
        byte[]? ipHash,
        DateTime nowUtc,
        CancellationToken cancellationToken);

    Task<SecurityTokenIssueRecord> IssueSecurityTokenAsync(
        string normalizedEmail,
        byte purpose,
        byte[] tokenHash,
        DateTime expiresAtUtc,
        byte[]? ipHash,
        DateTime nowUtc,
        CancellationToken cancellationToken);

    Task<bool> VerifyEmailAsync(
        byte[] tokenHash,
        DateTime nowUtc,
        CancellationToken cancellationToken);

    Task<bool> ResetPasswordAsync(
        byte[] tokenHash,
        string passwordHash,
        string securityStamp,
        DateTime nowUtc,
        CancellationToken cancellationToken);

    Task<PlatformUser?> FindByNormalizedEmailAsync(
        string normalizedEmail,
        CancellationToken cancellationToken);

    Task<PlatformUser?> FindByPublicIdAsync(
        Guid publicId,
        CancellationToken cancellationToken);

    Task<PlatformUser?> FindByIdAsync(long id, CancellationToken cancellationToken);

    Task<IReadOnlyCollection<string>> GetRolesAsync(
        long userId,
        CancellationToken cancellationToken);

    Task<LoginFailureRecord> RecordFailedLoginAsync(
        long userId,
        int maximumAttempts,
        TimeSpan lockoutDuration,
        DateTime nowUtc,
        CancellationToken cancellationToken);

    Task RecordSuccessfulLoginAsync(
        long userId,
        DateTime nowUtc,
        CancellationToken cancellationToken);

    Task CreateRefreshTokenAsync(
        RefreshTokenDescriptor token,
        DateTime createdAtUtc,
        CancellationToken cancellationToken);

    Task<ExternalIdentityRecord> CompleteExternalIdentityAsync(
        ExternalIdentityInput identity,
        string normalizedEmail,
        string passwordHash,
        string securityStamp,
        byte[] handoffTokenHash,
        DateTime handoffExpiresAtUtc,
        byte[]? ipHash,
        string? userAgent,
        DateTime nowUtc,
        CancellationToken cancellationToken);

    Task<ExternalIdentityRecord> LinkExternalIdentityAsync(
        Guid userPublicId,
        ExternalIdentityInput identity,
        DateTime nowUtc,
        CancellationToken cancellationToken);

    Task<ExternalHandoffRecord> ConsumeExternalHandoffAsync(
        byte[] tokenHash,
        DateTime nowUtc,
        CancellationToken cancellationToken);

    Task<RefreshRotationRecord> RotateRefreshTokenAsync(
        byte[] currentTokenHash,
        byte[] replacementTokenHash,
        Guid replacementJwtId,
        DateTime replacementExpiresAtUtc,
        byte[]? ipHash,
        string? userAgent,
        DateTime nowUtc,
        DateTime graceUntilUtc,
        CancellationToken cancellationToken);

    Task RevokeRefreshFamilyAsync(
        byte[] tokenHash,
        byte reason,
        DateTime nowUtc,
        CancellationToken cancellationToken);

    Task InvalidateSessionsAsync(
        long userId,
        string securityStamp,
        byte reason,
        DateTime nowUtc,
        CancellationToken cancellationToken);

    Task CreateMfaChallengeAsync(
        long userId,
        int securityVersion,
        byte[] tokenHash,
        DateTime expiresAtUtc,
        short maxAttempts,
        byte[]? ipHash,
        DateTime nowUtc,
        CancellationToken cancellationToken);

    Task<MfaChallengeRecord?> GetMfaChallengeAsync(
        byte[] tokenHash,
        CancellationToken cancellationToken);

    Task<bool> CompleteMfaChallengeAttemptAsync(
        long challengeId,
        bool succeeded,
        DateTime nowUtc,
        CancellationToken cancellationToken);

    Task MarkMfaConfirmedAsync(
        long userId,
        DateTime nowUtc,
        CancellationToken cancellationToken);

    Task ReplaceRecoveryCodesAsync(
        long userId,
        string hashKeyVersion,
        IReadOnlyCollection<byte[]> codeHashes,
        DateTime nowUtc,
        CancellationToken cancellationToken);

    Task<bool> TryConsumeRecoveryCodeAsync(
        long userId,
        string hashKeyVersion,
        byte[] codeHash,
        DateTime nowUtc,
        CancellationToken cancellationToken);
}

public sealed record SecurityTokenIssueRecord(
    byte ResultCode,
    long? UserId,
    string? Email,
    string? DisplayName);

public sealed record LoginFailureRecord(
    int AccessFailedCount,
    DateTime? LockoutEndUtc);

public sealed record MfaChallengeRecord(
    long Id,
    long UserId,
    int SecurityVersion,
    DateTime ExpiresAtUtc,
    short AttemptCount,
    short MaxAttempts,
    DateTime? ConsumedAtUtc);
