using System.Net;
using System.Net.Http.Json;
using System.Text.Json;
using System.Text.Json.Nodes;
using FundingPlatform.Core.Identity;
using FundingPlatform.Infrastructure.Persistence.Migrations;

namespace FundingPlatform.IntegrationTests;

public sealed partial class FundingEditorialEndpointTests
{
    private static JsonObject AiReviewPayload()
    {
        var report = JsonNode.Parse(File.ReadAllText(Path.Combine(SolutionRootLocator.Find(AppContext.BaseDirectory), "database/Evaluation/editorial-review.synthetic.json")))!;
        return new JsonObject { ["report"] = report, ["opportunityId"] = OpportunityId, ["baseETag"] = CurrentETag, ["note"] = "Country admission is not full eligibility.",
            ["decisions"] = new JsonObject(report["fields"]!.AsObject().Select(f => KeyValuePair.Create<string, JsonNode?>(f.Key, JsonValue.Create("pending")))) };
    }

    [Theory]
    [InlineData("valid", 200)]
    [InlineData("editorial", 200)]
    [InlineData("source", 422)]
    [InlineData("binding", 422)]
    [InlineData("non-admin", 403)]
    [InlineData("no-mfa", 403)]
    [InlineData("missing-etag", 428)]
    public async Task Ai_review_is_authorized_bound_and_saved_in_the_same_version_as_the_draft(string scenario, int status)
    {
        var review = AiReviewPayload();
        if (scenario == "editorial") review["report"]!["origin"] = "editorial-extraction";
        if (scenario == "binding") review["baseETag"] = NextETag;
        using var request = AuthenticatedRequest(HttpMethod.Put,
            $"/api/v1/admin/funding-opportunities/{OpportunityId:D}", scenario == "non-admin" ? "OrganizationOwner" : PlatformRoles.Admin, scenario != "no-mfa");
        if (scenario != "missing-etag") request.Headers.TryAddWithoutValidation("If-Match", CurrentETag);
        request.Headers.TryAddWithoutValidation("Idempotency-Key", "ai-review-update-test-0001");
        request.Content = JsonContent.Create(new { title = "Fondo de prueba", sponsorName = "Fundación Prueba",
            funders = new[] { new { funderId = FunderId, role = 1 } }, fundingSourceId = 7,
            sourceUrl = scenario == "source" ? "https://other.example/fund" : "https://foundation.example/fondo", coverKey = "auto", aiReview = review });
        using var response = await client.SendAsync(request);
        Assert.Equal(status, (int)response.StatusCode);
        if (status != 200) { Assert.Null(opportunities.LastWrittenData); return; }
        var data = opportunities.LastWrittenData!;
        Assert.NotNull(data.AiReview);
        Assert.Null(data.CloseDate);
        Assert.Null(data.MaximumAmount);
        Assert.Empty(data.CountryIds);
        using var snapshot = JsonDocument.Parse(opportunities.LastWrittenSnapshot!);
        Assert.Equal("KE", snapshot.RootElement.GetProperty("aiReview").GetProperty("report").GetProperty("geographyContext").GetProperty("projectCountry").GetString());
        Assert.Equal(0, opportunities.Calls); // no publication or review command
    }
}
