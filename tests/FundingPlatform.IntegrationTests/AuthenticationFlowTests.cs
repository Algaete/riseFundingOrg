using FundingPlatform.Application.Authentication;
using FundingPlatform.Core.Identity;
using FundingPlatform.Infrastructure.Persistence.Sql;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.AspNetCore.TestHost;
using Microsoft.Data.SqlClient;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.DependencyInjection.Extensions;

namespace FundingPlatform.IntegrationTests;

// Exercise the real Identity password validator, token issuers and application service.
// Only persistence and event recording are replaced. Accidental SQL access fails the test.
public sealed class AuthenticationFlowTests(ApiFactory factory) : IClassFixture<ApiFactory>
{
    private static readonly ClientRequestContext Context = new(null, "tests", "login-test");

    [Theory]
    [InlineData(false, false, LoginOutcome.Success)]
    [InlineData(true, false, LoginOutcome.MfaSetupRequired)]
    [InlineData(false, true, LoginOutcome.MfaRequired)]
    [InlineData(true, true, LoginOutcome.MfaRequired)]
    public async Task Password_and_external_sign_in_apply_the_same_mfa_policy(
        bool admin, bool mfaEnabled, LoginOutcome expected)
    {
        var store = new SignInStore
        {
            Roles = admin ? [PlatformRoles.Admin] : [],
            User = { TwoFactorEnabled = mfaEnabled }
        };
        await using var app = CreateApp(store);
        using var scope = app.Services.CreateScope();
        var service = scope.ServiceProvider.GetRequiredService<IAuthenticationService>();
        var credentials = scope.ServiceProvider.GetRequiredService<IIdentityCredentials>();
        var password = Guid.NewGuid().ToString("N");
        store.User.PasswordHash = credentials.HashPassword(store.User, password);

        var login = await service.LoginAsync(new(store.User.Email, password), Context, CancellationToken.None);
        AssertResult(login, expected, store);
        Assert.Equal(AuthenticationEvent.Login, store.LastEvent);
        Assert.Equal(expected switch
        {
            LoginOutcome.MfaSetupRequired => "mfa_setup_required",
            LoginOutcome.MfaRequired => "mfa_required",
            _ => null
        }, store.Reason);

        store.Refresh = null;
        store.Challenge = null;
        var external = await service.ExchangeExternalHandoffAsync(
            Guid.NewGuid().ToString("N"), Context, CancellationToken.None);
        AssertResult(external, expected, store);
        Assert.Equal(AuthenticationEvent.ExternalIdentity, store.LastEvent);
        Assert.Equal("external_exchange", store.Reason);
    }

    [Theory]
    [InlineData(-3600, true)]
    [InlineData(-3601, false)]
    [InlineData(30, true)]
    [InlineData(31, false)]
    [InlineData(null, false)]
    public async Task Admin_refresh_requires_a_recent_second_factor(int? offsetSeconds, bool accepted)
    {
        var store = new SignInStore
        {
            Roles = [PlatformRoles.SuperAdmin],
            MfaOffsetSeconds = offsetSeconds
        };
        await using var app = CreateApp(store);
        using var scope = app.Services.CreateScope();
        var service = scope.ServiceProvider.GetRequiredService<IAuthenticationService>();

        var result = await service.RefreshAsync(Guid.NewGuid().ToString("N"), Context, CancellationToken.None);

        Assert.Equal(accepted ? RefreshOutcome.Success : RefreshOutcome.SessionInvalidated, result.Outcome);
        Assert.Equal(accepted, result.Session is not null);
        Assert.Equal(accepted, result.RefreshToken is not null);
        Assert.Equal(!accepted, store.RefreshRevoked);
    }

    [Fact]
    public async Task Invalid_password_records_the_configured_lockout_without_opening_a_session()
    {
        var store = new SignInStore();
        await using var app = CreateApp(store);
        using var scope = app.Services.CreateScope();
        var service = scope.ServiceProvider.GetRequiredService<IAuthenticationService>();
        var credentials = scope.ServiceProvider.GetRequiredService<IIdentityCredentials>();
        store.User.PasswordHash = credentials.HashPassword(store.User, Guid.NewGuid().ToString("N"));

        var result = await service.LoginAsync(new(store.User.Email, "incorrect"), Context, CancellationToken.None);

        Assert.Equal(LoginOutcome.InvalidCredentials, result.Outcome);
        Assert.Equal((5, TimeSpan.FromMinutes(15)), store.FailedLogin);
        Assert.Equal(AuditOutcome.Failure, store.Outcome);
        Assert.Null(result.Session);
        Assert.Null(store.Refresh);
        Assert.Null(store.Challenge);
    }

    private static void AssertResult(LoginResult result, LoginOutcome expected, SignInStore store)
    {
        Assert.Equal(expected, result.Outcome);
        var fullSession = expected == LoginOutcome.Success;
        Assert.Equal(fullSession, result.Session is not null);
        Assert.Equal(fullSession, result.RefreshToken is not null);
        Assert.Equal(fullSession, store.Refresh is not null);
        Assert.Equal(fullSession ? AuditOutcome.Success : AuditOutcome.Deferred, store.Outcome);
        Assert.Equal(expected == LoginOutcome.MfaSetupRequired, result.MfaSetupToken is not null);
        Assert.Equal(expected == LoginOutcome.MfaRequired, result.MfaChallengeToken is not null);
        if (expected == LoginOutcome.MfaRequired)
            Assert.Equal((TimeSpan.FromMinutes(5), (short)5), store.Challenge);
        else
            Assert.Null(store.Challenge);
    }

    private WebApplicationFactory<Program> CreateApp(SignInStore store) =>
        factory.WithWebHostBuilder(builder => builder.ConfigureTestServices(services =>
        {
            services.RemoveAll<ISqlConnectionFactory>();
            services.AddSingleton<ISqlConnectionFactory, NoSql>();
            services.RemoveAll<IAuthenticationRepository>();
            services.AddSingleton<IAuthenticationRepository>(store);
            services.RemoveAll<IAuthenticationAudit>();
            services.AddSingleton<IAuthenticationAudit>(store);
        }));

    private sealed class NoSql : ISqlConnectionFactory
    {
        public SqlConnection CreateConnection() => throw new InvalidOperationException("Unexpected SQL access");
    }
}
