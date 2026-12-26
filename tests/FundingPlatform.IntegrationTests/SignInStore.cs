using FundingPlatform.Application.Authentication;
using FundingPlatform.Core.Identity;

namespace FundingPlatform.IntegrationTests;

// A new store per test keeps login and refresh decisions observable without a database.
internal sealed class SignInStore : IAuthenticationRepository, IAuthenticationAudit
{
    public PlatformUser User { get; } = new()
    {
        Id = 1, PublicId = Guid.NewGuid(), Email = "test@example.invalid",
        EmailConfirmed = true, Status = UserStatus.Active
    };
    public IReadOnlyCollection<string> Roles { get; init; } = [];
    public int? MfaOffsetSeconds { get; init; }
    public bool RefreshRevoked { get; private set; }
    public RefreshTokenDescriptor? Refresh { get; set; }
    public (TimeSpan Lifetime, short Attempts)? Challenge { get; set; }
    public (int Attempts, TimeSpan Duration)? FailedLogin { get; private set; }
    public AuthenticationEvent LastEvent { get; private set; }
    public AuditOutcome Outcome { get; private set; }
    public string? Reason { get; private set; }

    public Task WriteAsync(AuthenticationEvent eventType, AuditOutcome outcome, string? reasonCode,
        long? userId, ClientRequestContext context, DateTime nowUtc, CancellationToken cancellationToken)
    {
        LastEvent = eventType;
        Outcome = outcome;
        Reason = reasonCode;
        return Task.CompletedTask;
    }

    public Task<PlatformUser?> FindByNormalizedEmailAsync(
        string normalizedEmail,
        CancellationToken cancellationToken) =>
        Task.FromResult<PlatformUser?>(User);

    public Task<PlatformUser?> FindByIdAsync(long id, CancellationToken cancellationToken) =>
        Task.FromResult<PlatformUser?>(User);

    public Task<IReadOnlyCollection<string>> GetRolesAsync(long userId, CancellationToken cancellationToken) =>
        Task.FromResult(Roles);

    public Task<LoginFailureRecord> RecordFailedLoginAsync(
        long userId,
        int maximumAttempts,
        TimeSpan lockoutDuration,
        DateTime nowUtc,
        CancellationToken cancellationToken)
    {
        FailedLogin = (maximumAttempts, lockoutDuration);
        return Task.FromResult(new LoginFailureRecord(1, null));
    }

    public Task RecordSuccessfulLoginAsync(long userId, DateTime nowUtc, CancellationToken cancellationToken) =>
        Task.CompletedTask;

    public Task CreateRefreshTokenAsync(
        RefreshTokenDescriptor token,
        DateTime createdAtUtc,
        CancellationToken cancellationToken)
    {
        Refresh = token;
        return Task.CompletedTask;
    }

    public Task<ExternalHandoffRecord> ConsumeExternalHandoffAsync(
        byte[] tokenHash,
        DateTime nowUtc,
        CancellationToken cancellationToken) =>
        Task.FromResult(new ExternalHandoffRecord { UserId = User.Id, ResultCode = 0 });

    public Task CreateMfaChallengeAsync(
        long userId,
        int securityVersion,
        byte[] tokenHash,
        DateTime expiresAtUtc,
        short maxAttempts,
        byte[]? ipHash,
        DateTime nowUtc,
        CancellationToken cancellationToken)
    {
        Challenge = (expiresAtUtc - nowUtc, maxAttempts);
        return Task.CompletedTask;
    }

    public Task<byte> RegisterAsync(
        PlatformUser user,
        byte[] verificationTokenHash,
        DateTime verificationExpiresAtUtc,
        byte[]? ipHash,
        DateTime nowUtc,
        CancellationToken cancellationToken) =>
        throw new NotSupportedException();

    public Task<SecurityTokenIssueRecord> IssueSecurityTokenAsync(
        string normalizedEmail,
        byte purpose,
        byte[] tokenHash,
        DateTime expiresAtUtc,
        byte[]? ipHash,
        DateTime nowUtc,
        CancellationToken cancellationToken) =>
        throw new NotSupportedException();

    public Task<bool> VerifyEmailAsync(byte[] tokenHash, DateTime nowUtc, CancellationToken cancellationToken) =>
        throw new NotSupportedException();

    public Task<bool> ResetPasswordAsync(
        byte[] tokenHash,
        string passwordHash,
        string securityStamp,
        DateTime nowUtc,
        CancellationToken cancellationToken) =>
        throw new NotSupportedException();

    public Task<PlatformUser?> FindByPublicIdAsync(Guid publicId, CancellationToken cancellationToken) =>
        throw new NotSupportedException();

    public Task<ExternalIdentityRecord> CompleteExternalIdentityAsync(
        ExternalIdentityInput identity,
        string normalizedEmail,
        string passwordHash,
        string securityStamp,
        byte[] handoffTokenHash,
        DateTime handoffExpiresAtUtc,
        byte[]? ipHash,
        string? userAgent,
        DateTime nowUtc,
        CancellationToken cancellationToken) =>
        throw new NotSupportedException();

    public Task<ExternalIdentityRecord> LinkExternalIdentityAsync(
        Guid userPublicId,
        ExternalIdentityInput identity,
        DateTime nowUtc,
        CancellationToken cancellationToken) =>
        throw new NotSupportedException();

    public Task<RefreshRotationRecord> RotateRefreshTokenAsync(
        byte[] currentTokenHash,
        byte[] replacementTokenHash,
        Guid replacementJwtId,
        DateTime replacementExpiresAtUtc,
        byte[]? ipHash,
        string? userAgent,
        DateTime nowUtc,
        DateTime graceUntilUtc,
        CancellationToken cancellationToken) =>
        Task.FromResult(new RefreshRotationRecord
        {
            UserId = User.Id,
            MfaAuthenticated = true,
            MfaAuthenticatedAtUtc = MfaOffsetSeconds is int offset ? nowUtc.AddSeconds(offset) : null
        });

    public Task RevokeRefreshFamilyAsync(
        byte[] tokenHash,
        byte reason,
        DateTime nowUtc,
        CancellationToken cancellationToken)
    {
        RefreshRevoked = true;
        return Task.CompletedTask;
    }

    public Task InvalidateSessionsAsync(
        long userId,
        string securityStamp,
        byte reason,
        DateTime nowUtc,
        CancellationToken cancellationToken) =>
        throw new NotSupportedException();

    public Task<MfaChallengeRecord?> GetMfaChallengeAsync(byte[] tokenHash, CancellationToken cancellationToken) =>
        throw new NotSupportedException();

    public Task<bool> CompleteMfaChallengeAttemptAsync(
        long challengeId,
        bool succeeded,
        DateTime nowUtc,
        CancellationToken cancellationToken) =>
        throw new NotSupportedException();

    public Task MarkMfaConfirmedAsync(long userId, DateTime nowUtc, CancellationToken cancellationToken) =>
        throw new NotSupportedException();

    public Task ReplaceRecoveryCodesAsync(
        long userId,
        string hashKeyVersion,
        IReadOnlyCollection<byte[]> codeHashes,
        DateTime nowUtc,
        CancellationToken cancellationToken) =>
        throw new NotSupportedException();

    public Task<bool> TryConsumeRecoveryCodeAsync(
        long userId,
        string hashKeyVersion,
        byte[] codeHash,
        DateTime nowUtc,
        CancellationToken cancellationToken) =>
        throw new NotSupportedException();
}
