using System.Security.Claims;
using Azure.Core;
using FundingPlatform.Api.Authorization;
using FundingPlatform.Api.Endpoints;
using FundingPlatform.Application.Authentication;
using FundingPlatform.Core.Identity;
using FundingPlatform.Infrastructure.Configuration;
using FundingPlatform.Infrastructure.Identity;
using FundingPlatform.Infrastructure.Identity.Configuration;
using FundingPlatform.Infrastructure.Identity.Cryptography;
using FundingPlatform.Infrastructure.Identity.Persistence;
using Microsoft.AspNetCore.Authentication.JwtBearer;
using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.DataProtection;
using Microsoft.AspNetCore.Identity;
using Microsoft.Extensions.Options;
using Microsoft.IdentityModel.Tokens;

namespace FundingPlatform.Api.Configuration;

internal static class IdentityServices
{
    public static void AddIdentityServices(this WebApplicationBuilder builder, TokenCredential azureCredential)
    {
        builder.Services
            .AddOptions<AuthenticationOptions>()
            .Bind(builder.Configuration.GetSection(AuthenticationOptions.SectionName))
            .Validate(AuthenticationOptions.IsValid, "La configuración criptográfica de autenticación no es válida.")
            .ValidateOnStart();
        builder.Services
            .AddOptions<AzureSecurityOptions>()
            .Bind(builder.Configuration.GetSection(AzureSecurityOptions.SectionName))
            .Validate(
                options => builder.Environment.IsEnvironment("Testing") || AzureSecurityOptions.IsValid(options),
                "La configuración AzureSecurity no es válida.")
            .ValidateOnStart();

        var dataProtection = builder.Services
            .AddDataProtection()
            .SetApplicationName("FundingPlatform")
            .SetDefaultKeyLifetime(TimeSpan.FromDays(90));
        if (builder.Environment.IsEnvironment("Testing"))
        {
            dataProtection.UseEphemeralDataProtectionProvider();
        }
        else
        {
            var dataProtectionBlobUri = builder.Configuration["AzureSecurity:DataProtectionBlobUri"];
            var dataProtectionKeyUri = builder.Configuration["AzureSecurity:DataProtectionKeyUri"];
            if (!Uri.TryCreate(dataProtectionBlobUri, UriKind.Absolute, out var blobUri) ||
                !Uri.TryCreate(dataProtectionKeyUri, UriKind.Absolute, out var protectionKeyUri))
            {
                throw new InvalidOperationException("Las URI de Data Protection no están configuradas.");
            }

            dataProtection
                .PersistKeysToAzureBlobStorage(blobUri, azureCredential)
                .ProtectKeysWithAzureKeyVault(protectionKeyUri, azureCredential);
        }

        builder.Services
            .AddIdentityCore<PlatformUser>(options =>
            {
                options.Password.RequiredLength = 12;
                options.Password.RequiredUniqueChars = 4;
                options.Password.RequireDigit = false;
                options.Password.RequireLowercase = false;
                options.Password.RequireNonAlphanumeric = false;
                options.Password.RequireUppercase = false;
                options.Lockout.AllowedForNewUsers = true;
                options.Lockout.MaxFailedAccessAttempts = 5;
                options.Lockout.DefaultLockoutTimeSpan = TimeSpan.FromMinutes(15);
                options.User.RequireUniqueEmail = true;
                options.SignIn.RequireConfirmedEmail = true;
            })
            .AddUserStore<DapperUserStore>()
            .AddDefaultTokenProviders();
        builder.Services.Configure<PasswordHasherOptions>(options =>
        {
            options.CompatibilityMode = PasswordHasherCompatibilityMode.IdentityV3;
            options.IterationCount = 210_000;
        });

        builder.Services.AddScoped<SqlAuthenticationRepository>();
        builder.Services.AddScoped<IAuthenticationRepository>(services =>
            services.GetRequiredService<SqlAuthenticationRepository>());
        builder.Services.AddScoped<IIdentityCredentials, IdentityCredentials>();
        builder.Services.AddScoped<IAuthenticationAudit, AuthenticationAudit>();
        builder.Services.AddScoped<IAuthenticationTokens, SecureTokenGenerator>();
        builder.Services.AddSingleton<IAccessTokenIssuer, JwtTokenIssuer>();
        builder.Services.AddSingleton(services =>
            services.GetRequiredService<IOptions<AuthenticationOptions>>().Value.ToPolicy());
        builder.Services.AddSingleton<IAuthorizationHandler, RecentMfaHandler>();
        builder.Services.AddScoped<IAuthenticationService, AuthenticationService>();

        var authenticationBuilder = builder.Services
            .AddAuthentication(JwtBearerDefaults.AuthenticationScheme)
            .AddJwtBearer()
            .AddCookie(ExternalAuthenticationEndpoints.ExternalCookieScheme, options =>
            {
                options.Cookie.Name = "__Host-fp_external";
                options.Cookie.HttpOnly = true;
                options.Cookie.SecurePolicy = CookieSecurePolicy.Always;
                options.Cookie.SameSite = SameSiteMode.Lax;
                options.Cookie.Path = "/";
                options.ExpireTimeSpan = TimeSpan.FromMinutes(10);
                options.SlidingExpiration = false;
            });
        var entra = builder.Configuration
            .GetSection($"{AuthenticationOptions.SectionName}:External:Entra")
            .Get<EntraAuthenticationOptions>() ?? new EntraAuthenticationOptions();
        if (entra.Enabled)
        {
            authenticationBuilder.AddOpenIdConnect(
                ExternalAuthenticationEndpoints.EntraScheme,
                options => EntraOpenIdConnectConfiguration.Configure(options, entra));
        }
        builder.Services
            .AddOptions<JwtBearerOptions>(JwtBearerDefaults.AuthenticationScheme)
            .Configure<IOptions<AuthenticationOptions>>((options, authenticationOptions) =>
            {
                var jwt = authenticationOptions.Value.Jwt;
                options.MapInboundClaims = false;
                options.TokenValidationParameters = new TokenValidationParameters
                {
                    ValidateIssuer = true,
                    ValidIssuer = jwt.Issuer,
                    ValidateAudience = true,
                    ValidAudience = jwt.Audience,
                    ValidateIssuerSigningKey = true,
                    IssuerSigningKey = new SymmetricSecurityKey(Convert.FromBase64String(jwt.SigningKey)),
                    ValidAlgorithms = [SecurityAlgorithms.HmacSha512],
                    ValidateLifetime = true,
                    RequireExpirationTime = true,
                    RequireSignedTokens = true,
                    ClockSkew = TimeSpan.FromSeconds(30),
                    NameClaimType = ClaimTypes.Name,
                    RoleClaimType = ClaimTypes.Role
                };
            });
        builder.Services
            .AddAuthorizationBuilder()
            .AddPolicy("authenticated-session", policy =>
                policy.RequireAuthenticatedUser().RequireClaim("auth_level", "full", "mfa_setup"))
            .AddPolicy("full-session", policy =>
                policy.RequireAuthenticatedUser().RequireClaim("auth_level", "full"))
            .AddPolicy("admin-mfa", policy =>
                policy.RequireAuthenticatedUser()
                    .RequireClaim("auth_level", "full")
                    .RequireClaim("amr", "mfa")
                    .AddRequirements(new RecentMfaRequirement())
                    .RequireRole(PlatformRoles.Admin, PlatformRoles.SuperAdmin));
    }
}
