namespace FundingPlatform.Application.Authentication;

// Numeric values are persisted in the authentication event log.
public enum AuthenticationEvent : byte
{
    Registration = 0,
    EmailVerification = 1,
    Login = 2,
    Refresh = 3,
    Logout = 4,
    PasswordRecovery = 5,
    PasswordReset = 6,
    MfaChallenge = 7,
    ExternalIdentity = 8
}

public enum AuditOutcome : byte
{
    Success = 0,
    Failure = 1,
    Deferred = 2
}

public interface IAuthenticationAudit
{
    Task WriteAsync(
        AuthenticationEvent eventType,
        AuditOutcome outcome,
        string? reasonCode,
        long? userId,
        ClientRequestContext context,
        DateTime nowUtc,
        CancellationToken cancellationToken);
}
