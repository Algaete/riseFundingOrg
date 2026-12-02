using System.Security.Cryptography;
using System.Text.Json;
using FundingPlatform.Application.SourceDocuments;
using FundingPlatform.ExtractionWorkers.Extraction;
using FundingPlatform.Infrastructure.SourceDocuments.Configuration;
using UglyToad.PdfPig;
using UglyToad.PdfPig.DocumentLayoutAnalysis.TextExtractor;

// Local files only. Do not start a Functions host, load credentials or open network connections.
if (args.Length != 2 || args[1].Length != 64 || !args[1].All(Uri.IsHexDigit))
{
    Console.Error.WriteLine("Usage: FundingPlatform.DocumentEvaluation <local.pdf> <expected-sha256>");
    return 2;
}

try
{
    var policy = new SourceDocumentExtractionOptions().ToPolicy();
    using var timeout = new CancellationTokenSource(policy.Timeout);
    await using var file = File.OpenRead(args[0]);
    if (file.Length is < 1 || file.Length > policy.MaximumBytes)
        throw new InvalidDataException("PDF size outside the production extraction policy.");
    var sourceHash = await SHA256.HashDataAsync(file, timeout.Token);
    if (!CryptographicOperations.FixedTimeEquals(sourceHash, Convert.FromHexString(args[1])))
        throw new InvalidDataException("PDF does not match the reviewed snapshot hash.");
    file.Position = 0;
    await using var source = new SourceBlobRead(file, file.Length, "application/pdf", "local-snapshot", null);
    var result = await new SecurePdfTextExtractor().ExtractPdfAsync(source, policy, timeout.Token);

    // Coverage diagnostics use the same pinned parser, separately from the actual worker result.
    // A page with only a folio is still insufficient; this deliberately errs toward human review.
    file.Position = 0;
    using var document = PdfDocument.Open(file, new ParsingOptions
    {
        MaxStackDepth = policy.MaximumStackDepth, SkipMissingFonts = true, UseActualText = false
    });
    var pages = Enumerable.Range(1, document.NumberOfPages).Select(number =>
    {
        timeout.Token.ThrowIfCancellationRequested();
        var text = ContentOrderTextExtractor.GetText(document.GetPage(number));
        return new { number, meaningfulCharacters = text.Count(char.IsLetterOrDigit) };
    }).ToArray();
    Console.WriteLine(JsonSerializer.Serialize(new
    {
        schemaVersion = "pdf-extraction-observation-v1",
        sourceSha256 = Convert.ToHexStringLower(result.SourceContentHash),
        textSha256 = Convert.ToHexStringLower(result.ExtractedTextHash),
        parserCode = policy.ParserCode,
        parserVersion = policy.ParserVersion,
        parserSettingsSha256 = Convert.ToHexStringLower(policy.ParserSettingsHash),
        pageCount = result.PageCount,
        characterCount = result.CharacterCount,
        completedWithErrors = result.CompletedWithErrors,
        wasTruncated = result.WasTruncated,
        pages,
        text = result.Text,
        liveModelEvaluated = false
    }));
    return 0;
}
catch (Exception error) when (error is IOException or UnauthorizedAccessException or
                            InvalidOperationException or ArgumentException or
                            OperationCanceledException)
{
    // Do not print local paths or source contents on failure.
    Console.Error.WriteLine(JsonSerializer.Serialize(new { valid = false, errorType = error.GetType().Name }));
    return 2;
}
