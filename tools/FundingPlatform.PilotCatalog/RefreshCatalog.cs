using System.Data;
using System.Text.Json;
using Dapper;
using FundingPlatform.Infrastructure.Persistence.Migrations;
using Microsoft.Data.SqlClient;

internal static class RefreshCatalog
{
    internal const string Confirmation = "PUBLISH-THREE-REVIEWED-CHILE-OPPORTUNITIES-20261204";
    private const string Batch = "chile-catalog-refresh-2026-12-04";

    internal static async Task<int> RunAsync(string mode)
    {
        var local = mode == "--verify-refresh-local";
        var apply = mode == "--apply-refresh";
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
        if (apply && Environment.GetEnvironmentVariable("RF_CATALOG_REFRESH_CONFIRMATION") != Confirmation) return 64;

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
                await connection.QuerySingleAsync(await File.ReadAllTextAsync(Path.Combine(folder, "chile-catalog-community-2026-12-02.sql")),
                    new { CatalogJson = await File.ReadAllTextAsync(Path.Combine(folder, "chile-catalog-community-2026-12-02.json")) }, transaction);
            }

            // Read only the sixty-six previously reviewed public catalog entries, never user profiles.
            var previousIds = new List<Guid>();
            foreach (var prior in new[] { "chile-eligibility-catalog-2026-11", "chile-reviewed-catalog-2026-11-22", "chile-catalog-scale-2026-11-22", "chile-catalog-next-2026-11-23", "chile-catalog-more-2026-11-24", "chile-catalog-december-2026-12-02", "chile-catalog-community-2026-12-02" })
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
                if (result != new BatchResult(3, 0, 0)) throw new InvalidOperationException("Unexpected catalog counts.");
                var replay = await connection.QuerySingleAsync<BatchResult>(sql, new { CatalogJson = json }, transaction);
                if (replay != new BatchResult(0, 0, 3)) throw new InvalidOperationException("Replay changed the catalog.");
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
                    if (count != 69) throw new InvalidOperationException("Unexpected public catalog total.");
                }
                await connection.ExecuteAsync("""
                    IF (SELECT COUNT(*) FROM dbo.FundingPlatform_FundingOpportunities
                        WHERE PublicId IN ('ca042026-0000-4000-8000-000000000001','ca042026-0000-4000-8000-000000000002')
                        AND AmountStatus=0 AND Currency IS NULL AND MinAmount IS NULL AND MaxAmount IS NULL
                        AND OpenDate='2026-10-05' AND CloseDate='2027-02-18' AND CloseAtUtc='2027-02-19T04:59:00'
                        AND DeadlineTimeZoneId='America/New_York' AND RemoteApplication=2 AND Requirements LIKE N'%20 MB%')<>2
                      THROW 57820,N'HABRI deadline, no-cap semantics or electronic submission changed.',1;
                    IF NOT EXISTS(SELECT 1 FROM dbo.FundingPlatform_FundingOpportunities
                        WHERE PublicId='ca042026-0000-4000-8000-000000000001' AND EligibilityDescription LIKE N'%Chile%'
                        AND Requirements LIKE N'%IRB/IACUC%' AND Restrictions LIKE N'%procedimientos invasivos%')
                      THROW 57821,N'HABRI annual research safeguards lost.',1;
                    IF NOT EXISTS(SELECT 1 FROM dbo.FundingPlatform_FundingOpportunities
                        WHERE PublicId='ca042026-0000-4000-8000-000000000002' AND Summary LIKE N'%EE.UU.%'
                        AND EligibilityDescription LIKE N'%Estados Unidos%' AND EligibilityPolicyJson LIKE N'%CONDICIÓN TERRITORIAL%'
                        AND Restrictions LIKE N'%misma propuesta%')
                      THROW 57822,N'HABRI housing conditional geography or distinct-proposal requirement lost.',1;
                    IF NOT EXISTS(SELECT 1 FROM dbo.FundingPlatform_FundingOpportunities
                        WHERE PublicId='ca042026-0000-4000-8000-000000000003' AND AmountStatus=0 AND MaxAmount IS NULL
                        AND DeadlineType=2 AND CloseDate IS NULL AND CloseAtUtc IS NULL AND RequiresLegalEntity=1
                        AND Summary LIKE N'%recaudación%' AND Requirements LIKE N'%diez años%' AND Restrictions LIKE N'%Sólo compras futuras%')
                      THROW 57823,N'TiME crowdfunding contingency, future purchase or legal capacity lost.',1;
                    IF (SELECT COUNT(DISTINCT f.Id) FROM dbo.FundingPlatform_Funders f
                        JOIN dbo.FundingPlatform_FundingOpportunityFunders l ON l.FunderId=f.Id AND l.IsActive=1
                        JOIN dbo.FundingPlatform_FundingOpportunities o ON o.Id=l.FundingOpportunityId
                        WHERE o.PublicId IN ('ca042026-0000-4000-8000-000000000001','ca042026-0000-4000-8000-000000000002','ca042026-0000-4000-8000-000000000003'))<>2
                      THROW 57824,N'Three programs must reuse two funder identities.',1;
                    IF (SELECT COUNT(*) FROM dbo.FundingPlatform_FundingSources WHERE JSON_VALUE(ConfigurationJson,'$.curation')=N'chile-catalog-refresh-2026-12-04' AND JSON_VALUE(ConfigurationJson,'$.manualOnly')=N'true' AND ScheduleCron IS NULL)<>3
                      THROW 57825,N'Unexpected automated funding source.',1;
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
                    await connection.QuerySingleAsync<BatchResult>(sql, new { CatalogJson = json.Replace("20 MB", "21 MB") }, transaction);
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
