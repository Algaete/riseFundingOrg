using System.Data;
using System.Text.Json;
using Dapper;
using FundingPlatform.Infrastructure.Persistence.Migrations;
using Microsoft.Data.SqlClient;

internal static class CommunityCatalog
{
    internal const string Confirmation = "PUBLISH-SEVEN-COMMUNITY-CHILE-OPPORTUNITIES-20261202";
    private const string Batch = "chile-catalog-community-2026-12-02";

    internal static async Task<int> RunAsync(string mode)
    {
        var local = mode == "--verify-community-local";
        var apply = mode == "--apply-community";
        var settings = new SqlConnectionStringBuilder(Environment.GetEnvironmentVariable(
            local ? "RF_CATALOG_SQL_TEST_CONNECTION" : "AZURE_SQL_CONNECTION_STRING") ?? "");
        if (local)
        {
            if (settings.DataSource != "127.0.0.1,14363" || settings.InitialCatalog != "res" ||
                Environment.GetEnvironmentVariable("RF_CATALOG_SQL_TEST_CONFIRMATION") != "DISPOSABLE-LOCAL-SQL") return 64;
        }
        else if (settings.InitialCatalog != "risefunding-dev" ||
                 settings.DataSource != "tcp:sql-rf-dev-ag26rf01-centralus.database.windows.net,1433" ||
                 !settings.Encrypt || settings.TrustServerCertificate) return 64;
        if (apply && Environment.GetEnvironmentVariable("RF_CATALOG_COMMUNITY_CONFIRMATION") != Confirmation) return 64;

        var root = SolutionRootLocator.Find();
        var folder = Path.Combine(root, "database/Curation");
        var sql = await File.ReadAllTextAsync(Path.Combine(folder, Batch + ".sql"));
        var json = await File.ReadAllTextAsync(Path.Combine(folder, Batch + ".json"));
        await using var connection = new SqlConnection(settings.ConnectionString);
        try { await connection.OpenAsync(); }
        catch (SqlException error) { Console.Error.WriteLine($"Catalog connection failed: SQL {error.Number}."); return 1; }
        await using var transaction = (SqlTransaction)await connection.BeginTransactionAsync();
        try
        {
            if (local)
            {
                await EligibilityCatalog.Seed(connection, transaction, root);
                foreach (var prior in new[] { "chile-eligibility-catalog", "chile-reviewed-catalog-2026-11-22", "chile-catalog-scale-2026-11-22", "chile-catalog-next-2026-11-23" })
                {
                    var jsonName = prior == "chile-eligibility-catalog" ? prior + "-2026-11" : prior;
                    await connection.QuerySingleAsync(await File.ReadAllTextAsync(Path.Combine(folder, prior + ".sql")),
                        new { CatalogJson = await File.ReadAllTextAsync(Path.Combine(folder, jsonName + ".json")) }, transaction);
                }
                await connection.QuerySingleAsync(await File.ReadAllTextAsync(Path.Combine(folder, "chile-catalog-regions-2026-11-23.sql")),
                    new { CatalogJson = await File.ReadAllTextAsync(Path.Combine(folder, "chile-catalog-regions-2026-11-23.json")) }, transaction);
                await connection.QuerySingleAsync(await File.ReadAllTextAsync(Path.Combine(folder, "chile-catalog-more-2026-11-24.sql")),
                    new { CatalogJson = await File.ReadAllTextAsync(Path.Combine(folder, "chile-catalog-more-2026-11-24.json")) }, transaction);
                await connection.QuerySingleAsync(await File.ReadAllTextAsync(Path.Combine(folder, "chile-catalog-december-2026-12-02.sql")),
                    new { CatalogJson = await File.ReadAllTextAsync(Path.Combine(folder, "chile-catalog-december-2026-12-02.json")) }, transaction);
            }

            // Read only the fifty-nine previously reviewed public catalog entries, never user profiles.
            var previousIds = new List<Guid>();
            foreach (var prior in new[] { "chile-eligibility-catalog-2026-11", "chile-reviewed-catalog-2026-11-22", "chile-catalog-scale-2026-11-22", "chile-catalog-next-2026-11-23", "chile-catalog-more-2026-11-24", "chile-catalog-december-2026-12-02" })
            {
                using var document = JsonDocument.Parse(await File.ReadAllTextAsync(Path.Combine(folder, prior + ".json")));
                previousIds.AddRange(document.RootElement.GetProperty("funds").EnumerateArray()
                    .Select(fund => fund.GetProperty("id").GetGuid()));
            }
            var before = await PriorSnapshot(connection, transaction, previousIds);
            var result = await connection.QuerySingleAsync<BatchResult>(sql, new { CatalogJson = json }, transaction, commandTimeout: 90);
            if (before != await PriorSnapshot(connection, transaction, previousIds))
                throw new InvalidOperationException("Previously reviewed catalog changed.");
            if (local)
            {
                if (result != new BatchResult(7, 0, 0)) throw new InvalidOperationException("Unexpected catalog counts.");
                var replay = await connection.QuerySingleAsync<BatchResult>(sql, new { CatalogJson = json }, transaction);
                if (replay != new BatchResult(0, 0, 7)) throw new InvalidOperationException("Replay changed the catalog.");
                using (var publicRows = await connection.QueryMultipleAsync(
                    "dbo.FundingPlatform_usp_FundingOpportunity_Public_List", new { PageSize = 100 }, transaction,
                    commandType: CommandType.StoredProcedure))
                {
                    var count = await publicRows.ReadSingleAsync<long>();
                    var rows = (await publicRows.ReadAsync<PublicRow>()).ToDictionary(row => row.Slug);
                    using var document = JsonDocument.Parse(json);
                    foreach (var fund in document.RootElement.GetProperty("funds").EnumerateArray())
                    {
                        var row = rows[fund.GetProperty("slug").GetString()!];
                        var deadline = fund.GetProperty("closeUtc");
                        var expectedUtc = deadline.ValueKind == JsonValueKind.Null ? (DateTime?)null : deadline.GetDateTime();
                        if (row.DeadlineType != fund.GetProperty("deadlineType").GetInt32() ||
                            row.CloseAtUtc != expectedUtc || row.Currency != fund.GetProperty("currency").GetString() ||
                            row.MinAmount != NullableDecimal(fund.GetProperty("minAmount")) ||
                            row.MaxAmount != NullableDecimal(fund.GetProperty("maxAmount")) ||
                            row.DeadlinePrecision != fund.GetProperty("deadlinePrecision").GetInt32() ||
                            row.DeadlineTimeZoneId != fund.GetProperty("zone").GetString())
                            throw new InvalidOperationException($"Public SQL lost reviewed fields: {row.Slug}.");
                    }
                    if (count != 66) throw new InvalidOperationException("Unexpected public catalog total.");
                }
                await connection.ExecuteAsync("""
                    IF NOT EXISTS(SELECT 1 FROM dbo.FundingPlatform_FundingOpportunities WHERE PublicId='c9992026-0000-4000-8000-000000000001' AND MaxAmount=3000000 AND MinAmount IS NULL AND RequiresLegalEntity=1 AND RemoteApplication=1 AND CloseAtUtc='2026-12-11T17:00:00' AND EligibilityDescription LIKE N'%Valdivia%' AND Requirements LIKE N'%5%')
                      THROW 57720,N'Valdivia amount, physical delivery, deadline or conditions lost.',1;
                    IF NOT EXISTS(SELECT 1 FROM dbo.FundingPlatform_FundingOpportunities WHERE PublicId='c9992026-0000-4000-8000-000000000002' AND Currency IS NULL AND AmountStatus=0 AND MinAmount IS NULL AND MaxAmount IS NULL AND DeadlineType=2 AND CloseAtUtc IS NULL AND Summary LIKE N'%invitación%' AND Description LIKE N'%7.000%')
                      THROW 57721,N'GFCF typical range confused with hard bounds or concept-note stage lost.',1;
                    IF NOT EXISTS(SELECT 1 FROM dbo.FundingPlatform_FundingOpportunities WHERE PublicId='c9992026-0000-4000-8000-000000000003' AND MaxAmount=230000000 AND RequiresCofunding=1 AND MinimumOperatingYears=2 AND RequiresPriorExperience IS NULL AND CloseAtUtc='2027-01-12T20:00:00' AND Requirements LIKE N'%30 días%' AND Restrictions LIKE N'%no reciben subsidio%')
                      THROW 57722,N'ANID prerequisites, requested cap or associated-entity restriction lost.',1;
                    IF NOT EXISTS(SELECT 1 FROM dbo.FundingPlatform_FundingOpportunities WHERE PublicId='c9992026-0000-4000-8000-000000000004' AND AmountStatus=0 AND MaxAmount IS NULL AND CloseAtUtc='2027-01-12T19:00:00' AND Requirements LIKE N'%invitación%')
                      THROW 57724,N'Thrasher typical amounts or concept-paper deadline changed.',1;
                    IF NOT EXISTS(SELECT 1 FROM dbo.FundingPlatform_FundingOpportunities WHERE PublicId='c9992026-0000-4000-8000-000000000005' AND MaxAmount=26750 AND CloseAtUtc='2027-03-16T18:00:00' AND Requirements LIKE N'%Mentor%' AND Restrictions LIKE N'%NIH%')
                      THROW 57725,N'Early Career total cap, DST deadline or eligibility changed.',1;
                    IF NOT EXISTS(SELECT 1 FROM dbo.FundingPlatform_FundingOpportunities WHERE PublicId='c9992026-0000-4000-8000-000000000006' AND MinAmount=3000000 AND MaxAmount=3000000 AND FundingTypeId=2 AND CloseAtUtc IS NULL AND DeadlinePrecision=1 AND CloseDate='2027-04-30' AND Title LIKE N'%2028%' AND EligibilityDescription LIKE N'%750.000%')
                      THROW 57726,N'Hilton nomination cycle, cash prize or audit threshold changed.',1;
                    IF NOT EXISTS(SELECT 1 FROM dbo.FundingPlatform_FundingOpportunities WHERE PublicId='c9992026-0000-4000-8000-000000000007' AND AmountStatus=0 AND DeadlineType=2 AND CloseDate IS NULL AND EligibilityDescription LIKE N'%anteriores de AArk%' AND Restrictions LIKE N'%rutinaria%')
                      THROW 57727,N'AArk emergency eligibility confused with open general grant.',1;
                    IF (SELECT COUNT(*) FROM dbo.FundingPlatform_FundingSources WHERE JSON_VALUE(ConfigurationJson,'$.curation')=N'chile-catalog-community-2026-12-02' AND JSON_VALUE(ConfigurationJson,'$.manualOnly')=N'true' AND ScheduleCron IS NULL)<>7
                      THROW 57723,N'Unexpected automated funding source.',1;
                    """, transaction: transaction);
                using var batchDocument = JsonDocument.Parse(json);
                var targets = batchDocument.RootElement.GetProperty("funds").EnumerateArray().ToArray();
                for (var region = 1; region <= 16; region++)
                {
                    var slugs = new HashSet<string>();
                    // Include historical entries and paginate, so this check remains valid after deadlines pass.
                    for (var pageNumber = 1; ; pageNumber++)
                    {
                        var discovery = await connection.QuerySingleAsync<string>("dbo.FundingPlatform_usp_FundingDiscovery_Search",
                            new { FiltersJson = JsonSerializer.Serialize(new { countryId = 152, regionId = region, onlyOpen = false, page = pageNumber, pageSize = 50 }) },
                            transaction, commandType: CommandType.StoredProcedure);
                        using var page = JsonDocument.Parse(discovery);
                        var items = page.RootElement.GetProperty("items").EnumerateArray().ToArray();
                        foreach (var item in items)
                        {
                            if (!slugs.Add(item.GetProperty("slug").GetString()!))
                                throw new InvalidOperationException("Duplicate discovery entry across pages.");
                        }
                        if (slugs.Count == page.RootElement.GetProperty("totalCount").GetInt32()) break;
                        if (items.Length == 0 || pageNumber >= 10) throw new InvalidOperationException("Discovery pagination did not terminate.");
                    }
                    foreach (var target in targets)
                    {
                        var expected = target.GetProperty("regionIds").EnumerateArray().Any(id => id.GetInt32() == region);
                        if (slugs.Contains(target.GetProperty("slug").GetString()!) != expected)
                            throw new InvalidOperationException($"Reviewed territorial eligibility changed in region {region}.");
                    }
                    if (slugs.Contains("gef-comunidades-chile-2026") != (region is 4 or 10 or 13))
                        throw new InvalidOperationException("Existing GEF territorial restriction changed.");
                }
                try
                {
                    await connection.QuerySingleAsync<BatchResult>(sql, new { CatalogJson = json.Replace("3000000", "3000001") }, transaction);
                    throw new InvalidOperationException("Changed replay was accepted.");
                }
                catch (SqlException error) when (error.Number == 56913) { }
            }
            if (apply) await transaction.CommitAsync(); else await transaction.RollbackAsync();
            Console.WriteLine(JsonSerializer.Serialize(new { mode, result, previousEntriesUnchanged = previousIds.Count, committed = apply }));
            return 0;
        }
        catch (SqlException error)
        {
            if (transaction.Connection is not null) await transaction.RollbackAsync();
            Console.Error.WriteLine($"Catalog aborted: SQL {error.Number}, line {error.LineNumber}.");
            return 1;
        }
    }

    private static Task<string> PriorSnapshot(SqlConnection connection, SqlTransaction transaction, List<Guid> ids) =>
        connection.QuerySingleAsync<string>("""
            SELECT (SELECT o.*,JSON_QUERY((SELECT ContentVersion,ContentHash FROM dbo.FundingPlatform_FundingOpportunityVersions v
              WHERE v.FundingOpportunityId=o.Id ORDER BY ContentVersion FOR JSON PATH)) AS versions
              FROM dbo.FundingPlatform_FundingOpportunities o WHERE o.PublicId IN @ids ORDER BY o.PublicId FOR JSON PATH)
            """, new { ids }, transaction);

    private static decimal? NullableDecimal(JsonElement value) => value.ValueKind == JsonValueKind.Null ? null : value.GetDecimal();

    private sealed record BatchResult(int InsertedCount, int UpdatedCount, int AlreadyAppliedCount);
    private sealed class PublicRow
    {
        public string Slug { get; init; } = "";
        public string? Currency { get; init; }
        public int DeadlineType { get; init; }
        public decimal? MinAmount { get; init; }
        public decimal? MaxAmount { get; init; }
        public int DeadlinePrecision { get; init; }
        public string? DeadlineTimeZoneId { get; init; }
        public DateTime? CloseAtUtc { get; init; }
    }
}
