using System.Security.Claims;
using System.Text.Json;
using Azure;
using FundingPlatform.Application.FundingOpportunities;
using FundingPlatform.Core.FundingOpportunities;

namespace FundingPlatform.Api.Endpoints;

public static class EditorialCaptureEndpoints
{
    public static IEndpointRouteBuilder MapEditorialCaptureEndpoints(this IEndpointRouteBuilder endpoints)
    {
        var group = endpoints.MapGroup("/api/v1/admin/funding-opportunities/{id:guid}/source-capture")
            .WithTags("Editorial source capture").RequireAuthorization("admin-mfa");
        group.MapGet("", GetAsync).RequireRateLimiting("organization-funding-read");
        group.MapPost("", StartAsync).RequireRateLimiting("organization-write");
        group.MapPost("/{job:guid}/approve", ApproveAsync).RequireRateLimiting("organization-write");
        group.MapPost("/{job:guid}/dispatch", DispatchAsync).RequireRateLimiting("organization-write");
        group.MapPost("/{job:guid}/close", CloseAsync).RequireRateLimiting("organization-write");
        return endpoints;
    }

    private static Task<IResult> GetAsync(Guid id, ClaimsPrincipal principal, HttpContext context,
        FundingOpportunityEditorialService editorial, EditorialCaptureService capture, CancellationToken token) =>
        WithOriginal(id, principal, context, editorial, false, async (actor, item, etag) =>
            Results.Ok(await capture.GetAsync(id, item.Data.SourceUrl ?? "", etag, token)), token);

    private static Task<IResult> StartAsync(Guid id, EditorialCaptureRequest data, ClaimsPrincipal principal, HttpContext context,
        FundingOpportunityEditorialService editorial, EditorialCaptureService capture, CancellationToken token) =>
        WithOriginal(id, principal, context, editorial, true, async (actor, item, etag) =>
        {
            await capture.StartAsync(actor, id, item.Data.SourceUrl ?? "", etag, item.ContentVersion, data, token);
            return Results.Accepted(value: new { jobId = data.RequestId });
        }, token);

    private static Task<IResult> ApproveAsync(Guid id, Guid job, EditorialCaptureApproval data, ClaimsPrincipal principal,
        HttpContext context, FundingOpportunityEditorialService editorial, EditorialCaptureService capture, CancellationToken token) =>
        WithOriginal(id, principal, context, editorial, true, async (actor, item, etag) =>
        {
            await capture.ApproveAsync(actor, id, job, item.Data.SourceUrl ?? "", etag, data, token);
            return Results.Accepted(value: new { jobId = job });
        }, token);

    private static Task<IResult> DispatchAsync(Guid id, Guid job, ClaimsPrincipal principal, HttpContext context,
        FundingOpportunityEditorialService editorial, EditorialCaptureService capture, CancellationToken token) =>
        WithOriginal(id, principal, context, editorial, true, async (_, _, _) =>
        {
            await capture.DispatchAsync(id, job, token);
            return Results.Accepted(value: new { jobId = job });
        }, token);

    private static Task<IResult> CloseAsync(Guid id, Guid job, ClaimsPrincipal principal, HttpContext context,
        FundingOpportunityEditorialService editorial, EditorialCaptureService capture, CancellationToken token) =>
        WithOriginal(id, principal, context, editorial, false, async (_, _, _) =>
        {
            await capture.CloseAsync(id, job, token);
            return Results.NoContent();
        }, token);

    private static async Task<IResult> WithOriginal(Guid id, ClaimsPrincipal principal, HttpContext context,
        FundingOpportunityEditorialService editorial, bool requireVersion,
        Func<Guid, FundingOpportunityAdminDetails, string, Task<IResult>> action, CancellationToken token)
    {
        if (!ProjectEndpointResults.TryGetUserId(principal, out var actor)) return Results.Unauthorized();
        var original = await editorial.GetAdminAsync(actor, id, token);
        if (original.Outcome == FundingEditorialOutcome.Forbidden) return Results.Forbid();
        if (original.Value is not { } item) return Results.NotFound();
        if (requireVersion)
        {
            if (!ProjectEndpointResults.TryParseETag(context.Request.Headers.IfMatch.ToString(), out var version))
                return Failure(428, "capture-version-required");
            if (!version.SequenceEqual(item.RowVersion)) return Failure(412, "capture-stale");
        }
        context.Response.Headers.CacheControl = "no-store";
        try { return await action(actor, item, $"\"{Convert.ToHexString(item.RowVersion)}\""); }
        catch (EditorialCaptureException error)
        {
            return Failure(error.Code switch
            {
                "capture-disabled" => 503, "capture-not-found" => 404, "capture-stale" => 412,
                "capture-invalid-request" => 422, "capture-daily-limit" => 429,
                "capture-invalid-report" or "capture-invalid-state" => 502, _ => 409
            }, error.Code);
        }
        catch (RequestFailedException) { return Failure(503, "capture-storage-unavailable"); }
        catch (Exception error) when (error is JsonException or KeyNotFoundException or FormatException or InvalidOperationException)
        { return Failure(502, "capture-invalid-state"); }
    }
    private static IResult Failure(int status, string code) => ProjectEndpointResults.Problem(status,
        "No fue posible completar la captura editorial", null, code);
}
