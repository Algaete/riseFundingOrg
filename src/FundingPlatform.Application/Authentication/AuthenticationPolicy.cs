namespace FundingPlatform.Application.Authentication;

// Only durations, limits and the key version cross into Application. Keys stay with the adapters.
public sealed record AuthenticationPolicy(
    int VerificationHours,
    int PasswordResetMinutes,
    int RefreshLifetimeDays,
    int RotationGraceSeconds,
    int ChallengeMinutes,
    int MaxMfaAttempts,
    int RecoveryCodeCount,
    string RecoveryCodePepperVersion,
    int AdminSessionMinutes,
    int HandoffMinutes)
{
    public static bool IsRecentMfa(DateTime authenticatedAtUtc, DateTime nowUtc, int maxAgeMinutes) =>
        authenticatedAtUtc <= nowUtc.AddSeconds(30) &&
        authenticatedAtUtc >= nowUtc.AddMinutes(-maxAgeMinutes);
}
