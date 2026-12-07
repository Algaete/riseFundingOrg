using System.Text.Json;
using System.Text.Json.Nodes;
using FundingPlatform.Application.FundingOpportunities;
using FundingPlatform.Infrastructure.Persistence.FundingOpportunities;
using FundingPlatform.Infrastructure.Persistence.Migrations;

namespace FundingPlatform.UnitTests;

public sealed class FundingAiReviewTests
{
    private static readonly Guid Id = Guid.Parse("cccccccc-cccc-cccc-cccc-cccccccccccc");
    private static readonly byte[] Version = Convert.FromHexString("0102030405060708");

    private static JsonObject Review()
    {
        var report = JsonNode.Parse(File.ReadAllText(Path.Combine(SolutionRootLocator.Find(AppContext.BaseDirectory), "database/Evaluation/editorial-review.synthetic.json")))!;
        return new JsonObject { ["report"] = report, ["opportunityId"] = Id, ["baseETag"] = "\"0102030405060708\"", ["note"] = "Revisar lista externa; no confirma elegibilidad.",
            ["decisions"] = new JsonObject(report["fields"]!.AsObject().Select(f => KeyValuePair.Create<string, JsonNode?>(f.Key, JsonValue.Create("pending")))) };
    }
    private static JsonElement Element(JsonNode value) => JsonSerializer.SerializeToElement(value);
    private static bool Valid(JsonNode review) => FundingAiReviewRules.IsValid(Element(review), Id, Version, "https://foundation.example/fondo");

    [Fact]
    public void Unicode_citations_and_distinct_country_dimensions_survive_the_persistence_envelope()
    {
        var review = Review();
        Assert.True(Valid(review));
        using var persisted = JsonDocument.Parse(SqlFundingOpportunityEditorialRepository.SerializeAiReviewEvidence(Element(review)));
        var evidence = persisted.RootElement[0];
        Assert.Equal(FundingAiReviewRules.EvidencePath, evidence.GetProperty("fieldPath").GetString());
        Assert.Equal(review.ToJsonString(), JsonNode.Parse(evidence.GetProperty("valueJson").GetRawText())!.ToJsonString());
        Assert.True(evidence.GetProperty("isManualLock").GetBoolean());
        Assert.Equal(JsonValueKind.Null, evidence.GetProperty("confidence").ValueKind);
        Assert.False(evidence.GetProperty("valueJson").GetProperty("report").GetProperty("fields").GetProperty("applicantCountryEligible").GetProperty("value").GetBoolean());
        Assert.Equal("[]", SqlFundingOpportunityEditorialRepository.SerializeAiReviewEvidence(null));
    }

    [Theory]
    [InlineData("offline-evaluation", true)]
    [InlineData("editorial-extraction", true)]
    [InlineData("automatically-verified", false)]
    public void Only_explicit_report_origins_are_accepted(string origin, bool valid)
    {
        var review = Review(); review["report"]!["origin"] = origin;
        Assert.Equal(valid, Valid(review));
    }

    [Theory]
    [InlineData("quote")]
    [InlineData("offset")]
    [InlineData("hash")]
    [InlineData("country")]
    [InlineData("dimension")]
    [InlineData("promote-conflict")]
    [InlineData("source")]
    [InlineData("etag")]
    [InlineData("id")]
    [InlineData("extra")]
    [InlineData("decision")]
    public void Tampered_or_misbound_reports_are_rejected(string change)
    {
        var review = Review();
        var report = review["report"]!;
        var claim = report["fields"]!["applicantCountryEligible"]!["claims"]![0]!;
        switch (change)
        {
            case "quote": claim["citations"]![0]!["quote"] = "A fabricated citation"; break;
            case "offset": claim["citations"]![0]!["end"] = 10; break;
            case "hash": report["segments"]![0]!["textSha256"] = new string('a', 64); break;
            case "country": claim["countryCode"] = "CL"; break;
            case "dimension": claim["dimension"] = "project_location"; break;
            case "promote-conflict": report["fields"]!["cashMax"]!["status"] = "known"; report["fields"]!["cashMax"]!["value"] = 1000; break;
            case "source": report["sourceUrl"] = "https://other.example/fund"; break;
            case "etag": review["baseETag"] = "\"1111111111111111\""; break;
            case "id": review["opportunityId"] = Guid.NewGuid(); break;
            case "extra": report["expectedAnswers"] = new JsonObject(); break;
            case "decision": review["decisions"]!["cashMax"] = "published"; break;
        }
        Assert.False(Valid(review));
    }

    [Fact]
    public void New_records_and_oversized_or_malformed_payloads_are_rejected()
    {
        Assert.False(FundingAiReviewRules.IsValid(Element(Review()), null, null, "https://foundation.example/fondo"));
        Assert.False(Valid(new JsonObject()));
        var review = Review(); review["note"] = new string('x', 800001);
        Assert.False(Valid(review));
    }
}
