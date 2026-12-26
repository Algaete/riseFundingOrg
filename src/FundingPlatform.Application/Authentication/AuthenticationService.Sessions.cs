using FundingPlatform.Core.Identity;

namespace FundingPlatform.Application.Authentication;

public sealed partial class AuthenticationService
{
    private const byte LogoutReason = 1;

    public async Task<RefreshResult> RefreshAsync(
        string refreshToken,
        ClientRequestContext context,
        CancellationToken cancellationToken)
    {
        if (!IsPlausibleOpaqueToken(refreshToken))
        {
            return new RefreshResult(RefreshOutcome.Invalid);
        }

        var nowUtc = UtcNow();
        var replacementRawToken = tokens.GenerateOpaqueToken();
        var replacementJwtId = Guid.NewGuid();
        var replacementExpires = nowUtc.AddDays(policy.RefreshLifetimeDays);
        var record = await repository.RotateRefreshTokenAsync(
            tokens.HashOpaqueToken(refreshToken),
            tokens.HashOpaqueToken(replacementRawToken),
            replacementJwtId,
            replacementExpires,
            HashIp(context),
            context.NormalizedUserAgent(),
            nowUtc,
            nowUtc.AddSeconds(policy.RotationGraceSeconds),
            cancellationToken);

        var outcome = record.ResultCode switch
        {
            1 => RefreshOutcome.Invalid,
            2 => RefreshOutcome.Expired,
            3 => RefreshOutcome.ReplayDetected,
            4 => RefreshOutcome.SessionInvalidated,
            5 => RefreshOutcome.Conflict,
            _ => RefreshOutcome.Success
        };
        if (outcome != RefreshOutcome.Success || record.UserId is null)
        {
            await audit.WriteAsync(AuthenticationEvent.Refresh,
                outcome == RefreshOutcome.Conflict ? AuditOutcome.Deferred : AuditOutcome.Failure,
                outcome.ToString().ToLowerInvariant(),
                record.UserId,
                context,
                nowUtc,
                cancellationToken);
            return new RefreshResult(outcome);
        }

        var user = await repository.FindByIdAsync(record.UserId.Value, cancellationToken);
        if (user is null)
        {
            return new RefreshResult(RefreshOutcome.SessionInvalidated);
        }

        var roles = await repository.GetRolesAsync(user.Id, cancellationToken);
        var mfaAuthenticated = record.MfaAuthenticated == true &&
                               record.MfaAuthenticatedAtUtc.HasValue;
        var mfaIsRecent = mfaAuthenticated && record.MfaAuthenticatedAtUtc is { } authenticatedAt &&
            AuthenticationPolicy.IsRecentMfa(authenticatedAt, nowUtc, policy.AdminSessionMinutes);
        if (roles.Any(PlatformRoles.RequiresMfa) && !mfaIsRecent)
        {
            await repository.RevokeRefreshFamilyAsync(
                tokens.HashOpaqueToken(replacementRawToken),
                CredentialChangeReason,
                nowUtc,
                cancellationToken);
            return new RefreshResult(RefreshOutcome.SessionInvalidated);
        }

        var accessToken = accessTokens.Issue(
            user,
            roles,
            replacementJwtId,
            mfaAuthenticated,
            authenticationTimeUtc: record.MfaAuthenticatedAtUtc);
        var session = BuildSession(user, roles, accessToken);
        await audit.WriteAsync(AuthenticationEvent.Refresh, AuditOutcome.Success,
            null, user.Id, context, nowUtc, cancellationToken);
        return new RefreshResult(RefreshOutcome.Success, session, replacementRawToken);
    }

    public async Task LogoutAsync(
        string refreshToken,
        ClientRequestContext context,
        CancellationToken cancellationToken)
    {
        if (!IsPlausibleOpaqueToken(refreshToken))
        {
            return;
        }

        var nowUtc = UtcNow();
        await repository.RevokeRefreshFamilyAsync(
            tokens.HashOpaqueToken(refreshToken),
            LogoutReason,
            nowUtc,
            cancellationToken);
        await audit.WriteAsync(AuthenticationEvent.Logout, AuditOutcome.Success,
            null, null, context, nowUtc, cancellationToken);
    }

    public async Task LogoutAllAsync(
        Guid publicUserId,
        ClientRequestContext context,
        CancellationToken cancellationToken)
    {
        var user = await repository.FindByPublicIdAsync(publicUserId, cancellationToken);
        if (user is null)
        {
            return;
        }

        var nowUtc = UtcNow();
        await repository.InvalidateSessionsAsync(
            user.Id,
            Guid.NewGuid().ToString("N"),
            LogoutReason,
            nowUtc,
            cancellationToken);
        await audit.WriteAsync(AuthenticationEvent.Logout, AuditOutcome.Success,
            "logout_all", user.Id, context, nowUtc, cancellationToken);
    }

    public async Task<AuthenticatedUser?> GetCurrentUserAsync(
        Guid publicUserId,
        CancellationToken cancellationToken)
    {
        var user = await repository.FindByPublicIdAsync(publicUserId, cancellationToken);
        if (user is null || user.Status != UserStatus.Active)
        {
            return null;
        }

        var roles = await repository.GetRolesAsync(user.Id, cancellationToken);
        return BuildAuthenticatedUser(user, roles);
    }

    private async Task<LoginResult> CreateSessionAsync(
        PlatformUser user,
        IReadOnlyCollection<string> roles,
        bool mfaAuthenticated,
        ClientRequestContext context,
        DateTime nowUtc,
        CancellationToken cancellationToken)
    {
        var jwtId = Guid.NewGuid();
        var familyId = Guid.NewGuid();
        var rawRefreshToken = tokens.GenerateOpaqueToken();
        var refreshExpiry = nowUtc.AddDays(policy.RefreshLifetimeDays);
        var accessToken = accessTokens.Issue(
            user,
            roles,
            jwtId,
            mfaAuthenticated,
            authenticationTimeUtc: nowUtc);

        await repository.CreateRefreshTokenAsync(
            new RefreshTokenDescriptor(
                user.Id,
                user.SecurityVersion,
                mfaAuthenticated,
                mfaAuthenticated ? nowUtc : null,
                familyId,
                tokens.HashOpaqueToken(rawRefreshToken),
                jwtId,
                refreshExpiry,
                HashIp(context),
                context.NormalizedUserAgent()),
            nowUtc,
            cancellationToken);

        return new LoginResult(
            LoginOutcome.Success,
            BuildSession(user, roles, accessToken),
            rawRefreshToken);
    }

    private static AccessSession BuildSession(
        PlatformUser user,
        IReadOnlyCollection<string> roles,
        IssuedAccessToken accessToken)
    {
        return new AccessSession(
            accessToken.Token,
            accessToken.ExpiresAtUtc,
            BuildAuthenticatedUser(user, roles));
    }

    private static AuthenticatedUser BuildAuthenticatedUser(
        PlatformUser user,
        IReadOnlyCollection<string> roles)
    {
        return new AuthenticatedUser(
            user.PublicId,
            user.Email,
            user.DisplayName,
            user.PreferredLocale,
            roles,
            user.TwoFactorEnabled);
    }
}
