using System.Globalization;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace FundingPlatform.Application.FundingOpportunities;

/// <summary>Validates an imported advisory, not the authenticity or meaning of its source.</summary>
public static class FundingAiReviewRules
{
    public const string EvidencePath = "/editorialAiReview";
    private static readonly string[] MetadataKeys = ["countryCode", "dimension", "basis", "role"];
    private static readonly HashSet<string> Fields = ["cashMax", "currency", "closeDate", "applicantCountryEligible", "projectCountryEligible"];

    public static bool IsValid(JsonElement review, Guid? opportunityId, byte[]? rowVersion, string sourceUrl)
    {
        try
        {
            Require(Encoding.UTF8.GetByteCount(review.GetRawText()) <= 800_000);
            Keys(review, "report", "opportunityId", "baseETag", "decisions", "note");
            Require(opportunityId.HasValue && review.GetProperty("opportunityId").GetGuid() == opportunityId);
            Require(rowVersion is { Length: 8 } && Text(review, "baseETag", 18) == $"\"{Convert.ToHexString(rowVersion)}\"");
            Text(review, "note", 2000, allowEmpty: true);
            var report = review.GetProperty("report");
            Keys(report, "schema", "caseId", "origin", "sourceUrl", "sourceSha256", "textSha256", "planSha256", "requestedScope", "geographyContext", "segments", "fields");
            Require(Text(report, "schema", 40) == "editorial-ai-report-v1" && (Text(report, "origin", 40) is "offline-evaluation" or "editorial-extraction"));
            Text(report, "caseId", 100);
            Require(Text(report, "sourceUrl", 2000) == sourceUrl && Uri.TryCreate(sourceUrl, UriKind.Absolute, out var uri) && uri.Scheme == "https" && uri.UserInfo.Length == 0);
            Text(report, "requestedScope", 500);
            foreach (var key in new[] { "sourceSha256", "textSha256", "planSha256" }) HashText(report, key);
            var segments = report.GetProperty("segments");
            Require(segments.ValueKind == JsonValueKind.Array && segments.GetArrayLength() is >= 1 and <= 100);
            var texts = new Dictionary<string, (string Hash, string[] Runes)>();
            var full = new List<string>();
            foreach (var segment in segments.EnumerateArray())
            {
                Keys(segment, "id", "text", "textSha256");
                var id = Text(segment, "id", 100);
                var text = Text(segment, "text", 500_000);
                var hash = HashText(segment, "textSha256");
                Require(Hash(text) == hash && texts.TryAdd(id, (hash, text.EnumerateRunes().Select(r => r.ToString()).ToArray())));
                full.Add(text);
            }
            Require(Hash(string.Join("\n\n", full)) == HashText(report, "textSha256"));
            var fields = report.GetProperty("fields");
            Require(fields.ValueKind == JsonValueKind.Object && fields.EnumerateObject().Count() is >= 1 and <= 5);
            var names = fields.EnumerateObject().Select(f => f.Name).ToArray();
            Require(names.Distinct().Count() == names.Length && names.All(Fields.Contains));
            Keys(review.GetProperty("decisions"), names);
            var geo = report.GetProperty("geographyContext");
            Keys(geo, names.Where(f => f.EndsWith("CountryEligible", StringComparison.Ordinal)).Select(f => f == "applicantCountryEligible" ? "applicantCountry" : "projectCountry").ToArray());
            foreach (var country in geo.EnumerateObject()) Require(Regex.IsMatch(country.Value.GetString() ?? "", "^[A-Z]{2}$"));
            foreach (var field in fields.EnumerateObject())
            {
                var decision = review.GetProperty("decisions").GetProperty(field.Name).GetString();
                Require(decision is "pending" or "reviewed" or "rejected");
                ValidateField(field.Name, field.Value, geo, texts);
            }
            return true;
        }
        catch (Exception e) when (e is InvalidOperationException or KeyNotFoundException or FormatException or ArgumentException or JsonException)
        {
            return false;
        }
    }

    private static void ValidateField(string name, JsonElement field, JsonElement geo, Dictionary<string, (string Hash, string[] Runes)> texts)
    {
        Keys(field, "status", "value", "reason", "claims");
        var status = Text(field, "status", 20);
        Require(status is "known" or "unknown" or "hold" or "conflict");
        Text(field, "reason", 100);
        var value = field.GetProperty("value");
        if (status == "known") Value(name, value); else Require(value.ValueKind == JsonValueKind.Null);
        var claims = field.GetProperty("claims");
        Require(claims.ValueKind == JsonValueKind.Array && claims.GetArrayLength() <= 64);
        var requestedValues = new HashSet<string>();
        var orders = new HashSet<string>();
        var ambiguous = false;
        foreach (var claim in claims.EnumerateArray())
        {
            Keys(claim, "order", "scope", "value", "reason", "conditions", "countryCode", "dimension", "basis", "role", "citations");
            var order = Text(claim, "order", 10);
            var scope = Text(claim, "scope", 10);
            Require(order is "forward" or "reverse");
            Require(scope is "requested" or "other" or "ambiguous");
            Text(claim, "reason", 500);
            Value(name, claim.GetProperty("value"));
            if (scope == "requested") { requestedValues.Add(claim.GetProperty("value").ToString()); orders.Add(order); }
            ambiguous |= scope == "ambiguous";
            var conditions = claim.GetProperty("conditions");
            Require(conditions.ValueKind == JsonValueKind.Array && conditions.GetArrayLength() <= 6);
            foreach (var condition in conditions.EnumerateArray()) Require(condition.ValueKind == JsonValueKind.String && condition.GetString()!.Length is >= 1 and <= 1000);
            foreach (var key in MetadataKeys)
                Require(claim.GetProperty(key).ValueKind == JsonValueKind.Null || Text(claim, key, 100).Length > 0);
            if (name.EndsWith("CountryEligible", StringComparison.Ordinal))
            {
                Require(claim.GetProperty("countryCode").GetString() == geo.GetProperty(name == "applicantCountryEligible" ? "applicantCountry" : "projectCountry").GetString());
                if (scope == "requested")
                {
                    Require(claim.GetProperty("dimension").GetString() == (name == "applicantCountryEligible" ? "applicant_registration" : "project_location"));
                    var basis = claim.GetProperty("basis").GetString();
                    Require(basis is "named_country" or "worldwide");
                    if (basis == "worldwide") Require(claim.GetProperty("value").GetBoolean());
                }
            }
            var citations = claim.GetProperty("citations");
            Require(citations.ValueKind == JsonValueKind.Array && citations.GetArrayLength() is >= 1 and <= 8);
            var ids = new HashSet<string>();
            foreach (var citation in citations.EnumerateArray())
            {
                Keys(citation, "id", "segmentId", "start", "end", "quote", "textSha256");
                var segmentId = Text(citation, "segmentId", 100);
                Require(texts.TryGetValue(segmentId, out var segment));
                var start = citation.GetProperty("start").GetInt32();
                var end = citation.GetProperty("end").GetInt32();
                Require(start >= 0 && end > start && end <= segment.Runes.Length && end - start <= 800);
                Require(HashText(citation, "textSha256") == segment.Hash);
                Require(Text(citation, "quote", 1600) == string.Concat(segment.Runes[start..end]));
                var id = Text(citation, "id", 17);
                Require(id == "e" + Hash($"{segmentId}:{segment.Hash}:{start}:{end}")[..16] && ids.Add(id));
            }
        }
        // Do not allow a held or conflicting proposal to be relabelled as known.
        if (status == "known") Require(!ambiguous && orders.Count == 2 && requestedValues.SetEquals([value.ToString()]));
        if (status == "unknown") Require(!ambiguous && requestedValues.Count == 0);
        if (status == "conflict") Require(requestedValues.Count > 1);
    }

    private static void Value(string name, JsonElement value)
    {
        Require(name switch
        {
            "cashMax" => value.ValueKind == JsonValueKind.Number && value.TryGetInt64(out var n) && n is >= 0 and <= 1_000_000_000_000,
            "currency" => value.ValueKind == JsonValueKind.String && Regex.IsMatch(value.GetString()!, "^[A-Z]{3}$"),
            "closeDate" => value.ValueKind == JsonValueKind.String && Regex.IsMatch(value.GetString()!, "^[1-9][0-9]{3}-[0-9]{2}-[0-9]{2}$") && DateOnly.TryParseExact(value.GetString(), "yyyy-MM-dd", CultureInfo.InvariantCulture, DateTimeStyles.None, out _),
            _ => value.ValueKind is JsonValueKind.True or JsonValueKind.False
        });
    }

    private static void Keys(JsonElement item, params string[] keys)
    {
        Require(item.ValueKind == JsonValueKind.Object);
        var actual = item.EnumerateObject().Select(p => p.Name).ToArray();
        Require(actual.Length == keys.Length && actual.Distinct().Count() == actual.Length && actual.ToHashSet().SetEquals(keys));
    }
    private static string Text(JsonElement item, string key, int max, bool allowEmpty = false)
    {
        var value = item.GetProperty(key);
        Require(value.ValueKind == JsonValueKind.String);
        var text = value.GetString()!;
        Require(text.Length <= max && (allowEmpty || !string.IsNullOrWhiteSpace(text)));
        return text;
    }
    private static string HashText(JsonElement item, string key)
    {
        var value = Text(item, key, 64);
        Require(Regex.IsMatch(value, "^[a-f0-9]{64}$"));
        return value;
    }
    private static string Hash(string text) => Convert.ToHexStringLower(SHA256.HashData(Encoding.UTF8.GetBytes(text)));
    private static void Require(bool condition) { if (!condition) throw new ArgumentException("Invalid editorial AI review."); }
}
