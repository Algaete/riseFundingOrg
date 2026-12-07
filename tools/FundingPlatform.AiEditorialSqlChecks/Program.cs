using System.Text.Json;
using System.Text.Json.Nodes;
using Dapper;
using FundingPlatform.Application.FundingOpportunities;
using FundingPlatform.Core.FundingOpportunities;
using FundingPlatform.Infrastructure.Persistence.FundingOpportunities;
using FundingPlatform.Infrastructure.Persistence.Migrations;
using FundingPlatform.Infrastructure.Persistence.Sql;
using Microsoft.Data.SqlClient;
using Microsoft.Extensions.Configuration;

// Never load .env. Only an explicitly disposable loopback SQL instance is accepted.
if (args.Length != 1 || args[0] != "--verify" || Environment.GetEnvironmentVariable("RF_AI_SQL_CONFIRMATION") != "DISPOSABLE-LOCAL-SQL") return 64;
var settings = new SqlConnectionStringBuilder(Environment.GetEnvironmentVariable("RF_AI_SQL_CONNECTION") ?? "");
if (settings.DataSource != "127.0.0.1,14369" || settings.InitialCatalog != "res" || settings.IntegratedSecurity || settings.Authentication != SqlAuthenticationMethod.NotSpecified) return 64;
var factory = new SqlConnectionFactory(new ConfigurationBuilder().AddInMemoryCollection(
    new Dictionary<string, string?> { [SqlConnectionFactory.ConfigurationKey] = settings.ConnectionString }).Build());
var jsonOptions = new JsonSerializerOptions(JsonSerializerDefaults.Web);
var checks = 0;
void Check(bool condition, string name) { if (!condition) throw new InvalidOperationException(name); Console.WriteLine($"PASS {++checks}: {name}"); }
try
{
    await using (var master = new SqlConnection(new SqlConnectionStringBuilder(settings.ConnectionString) { InitialCatalog = "master" }.ConnectionString))
    {
        await master.OpenAsync();
        await master.ExecuteAsync("IF DB_ID(N'res') IS NOT NULL THROW 57200, 'Requires an empty disposable instance.', 1; CREATE DATABASE res;");
    }
    var root = SolutionRootLocator.Find();
    var runner = new DatabaseMigrationRunner(factory);
    var migrations = SqlScriptCatalog.DiscoverMigrations(root);
    var applied = await runner.ApplyAsync(migrations);
    Console.WriteLine($"LOCAL SQL: {applied.ExecutedScripts} migrations applied.");
    var actor = Guid.NewGuid();
    await using var connection = factory.CreateConnection();
    await connection.OpenAsync();
    await connection.ExecuteAsync("""
        INSERT dbo.FundingPlatform_Users
            (PublicId,Email,NormalizedEmail,DisplayName,PasswordHash,SecurityStamp,EmailConfirmed,Status,PreferredLocale,TwoFactorEnabled)
        VALUES (@Actor, @Email, UPPER(@Email), N'Synthetic AI reviewer', N'not-a-credential', CONVERT(nvarchar(36),@Actor),1,2,N'es-CL',1);
        DECLARE @ActorId bigint = SCOPE_IDENTITY();
        INSERT dbo.FundingPlatform_UserRoles(UserId,RoleId)
            SELECT @ActorId,Id FROM dbo.FundingPlatform_Roles WHERE NormalizedName=N'ADMIN';
        """, new { Actor = actor, Email = $"ai-review-{actor:N}@example.invalid" });
    var funders = new FunderEditorialService(new SqlFunderRepository(factory));
    var funder = await funders.CreateAsync(actor, new FunderData("Synthetic AI funder", "Disposable local test", "https://foundation.example", null, []), "local-ai-funder-0001", default);
    Check(funder.Outcome == FundingEditorialOutcome.Success, "create synthetic funder");
    var sourceId = await connection.QuerySingleAsync<int>("SELECT Id FROM dbo.FundingPlatform_FundingSources WHERE Name=N'Manual editorial';");
    var data = JsonSerializer.Deserialize<FundingOpportunityEditorialData>(JsonSerializer.Serialize(new {
        title = "Synthetic AI draft", sponsorName = "Synthetic AI funder", sourceUrl = "https://foundation.example/fondo", fundingSourceId = sourceId,
        coverKey = "auto", funders = new[] { new { funderPublicId = funder.EntityPublicId, role = 1 } },
        countryIds = Array.Empty<short>(), regionIds = Array.Empty<int>(), categoryIds = Array.Empty<int>(), beneficiaryTypeIds = Array.Empty<int>(), projectTypeIds = Array.Empty<int>()
    }, jsonOptions), jsonOptions)!;
    var repository = new SqlFundingOpportunityEditorialRepository(factory);
    var service = new FundingOpportunityEditorialService(repository, TimeProvider.System);
    var created = await service.CreateAsync(actor, data, "local-ai-draft-0001", default);
    Check(created.Outcome == FundingEditorialOutcome.Success, "create draft without AI or publication");
    var before = (await repository.GetAdminAsync(actor, created.EntityPublicId, default))!;
    var report = JsonNode.Parse(File.ReadAllText(Path.Combine(root, "database/Evaluation/editorial-review.synthetic.json")))!;
    var review = new JsonObject { ["report"] = report, ["opportunityId"] = created.EntityPublicId,
        ["baseETag"] = $"\"{Convert.ToHexString(before.RowVersion)}\"", ["note"] = "🧪 Review external country list; no automatic eligibility.",
        ["decisions"] = new JsonObject(report["fields"]!.AsObject().Select(f => KeyValuePair.Create<string, JsonNode?>(f.Key, JsonValue.Create("pending")))) };
    var input = before.Data with { AiReview = JsonSerializer.SerializeToElement(review) };
    var saved = await service.UpdateAsync(actor, created.EntityPublicId, before.RowVersion, input, "local-ai-save-0001", default);
    Check(saved.Outcome == FundingEditorialOutcome.Success, "save advisory and draft atomically through the real repository");
    var after = (await repository.GetAdminAsync(actor, created.EntityPublicId, default))!;
    var evidence = after.Evidence.Single(e => e.FieldPath == FundingAiReviewRules.EvidencePath && e.IsSelected);
    Check(JsonNode.DeepEquals(review, JsonNode.Parse(evidence.ValueJson)), "full report, Unicode citations, notes and decisions round-trip through SQL");
    Check(after.ContentVersion == before.ContentVersion + 1 && after.PublicationStatus == FundingPublicationStatus.Draft, "one new version, still a draft");
    Check(after.Data.CloseDate == before.Data.CloseDate && after.Data.MaximumAmount == before.Data.MaximumAmount && after.Data.GeographicScope == before.Data.GeographicScope && after.Data.CountryIds.SequenceEqual(before.Data.CountryIds), "proposals never overwrite editorial fields");
    Check(evidence.CreatedAtUtc == after.UpdatedAtUtc, "review timestamp identifies the saved record version");
    var replay = await service.UpdateAsync(actor, created.EntityPublicId, before.RowVersion, input, "local-ai-save-0001", default);
    Check(replay.WasReplay && replay.Outcome == FundingEditorialOutcome.Success, "same request is replayed without duplicate evidence");
    var stale = await service.UpdateAsync(actor, created.EntityPublicId, before.RowVersion, input, "local-ai-stale-0001", default);
    Check(stale.Outcome == FundingEditorialOutcome.PreconditionFailed, "stale ETag is rejected by SQL");
    var invalid = await service.UpdateAsync(actor, created.EntityPublicId, after.RowVersion, input with { SourceUrl = "https://other.example/fund" }, "local-ai-invalid-0001", default);
    Check(invalid.Outcome == FundingEditorialOutcome.ValidationFailed, "wrong source or binding is rejected before mutation");
    var edited = await service.UpdateAsync(actor, created.EntityPublicId, after.RowVersion, after.Data with { Title = "Later manual edit" }, "local-ai-edit-0001", default);
    Check(edited.Outcome == FundingEditorialOutcome.Success, "normal editing remains available");
    var final = (await repository.GetAdminAsync(actor, created.EntityPublicId, default))!;
    Check(final.Evidence.Count(e => e.FieldPath == FundingAiReviewRules.EvidencePath) == 1 && final.UpdatedAtUtc > evidence.CreatedAtUtc && final.ContentVersion == before.ContentVersion + 2, "historical advisory survives edits and becomes stale; no replay duplicates");
    Console.WriteLine($"LOCAL SQL PASS: {checks} checks; no cloud connection, publication or AI request.");
    return 0;
}
catch (SqlException e) { Console.Error.WriteLine($"Local SQL error {e.Number}, line {e.LineNumber}."); return 1; }
catch (Exception e) when (e is MigrationException or FundingEditorialDataException or InvalidOperationException)
{ Console.Error.WriteLine($"Local check failed: {e.GetType().Name}; {e.Message}"); return 1; }
