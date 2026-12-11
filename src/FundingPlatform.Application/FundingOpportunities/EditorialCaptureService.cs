using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace FundingPlatform.Application.FundingOpportunities;

public sealed record EditorialCaptureOptions
{
    public bool Enabled { get; init; }
    public string BlobServiceUri { get; init; } = "";
    public string QueueServiceUri { get; init; } = "";
    public string ManagedIdentityClientId { get; init; } = "";
    public int DailyCaptureLimit { get; init; } = 20;
    public decimal MaximumRunUsd { get; init; } = 0.10m;
    public decimal MonthlyBudgetUsd { get; init; } = 1m;
    public DateTimeOffset? ApprovalExpiresAtUtc { get; init; }
    public bool Available(DateTimeOffset now) => Enabled && ApprovalExpiresAtUtc > now &&
        MaximumRunUsd == 0.10m && MonthlyBudgetUsd == 1m && DailyCaptureLimit is >= 1 and <= 20;
}

public sealed record EditorialCaptureRequest(Guid RequestId, string Scope, string? ApplicantCountry, string? ProjectCountry);
public sealed record EditorialCaptureApproval(string WorkflowSha256);
public sealed record EditorialCaptureState
{
    public int Version { get; init; } = 1;
    public Guid JobId { get; init; }
    public Guid OpportunityId { get; init; }
    public Guid ActorId { get; init; }
    public string SourceUrl { get; init; } = "";
    public string BaseETag { get; init; } = "";
    public int ContentVersion { get; init; }
    public string Scope { get; init; } = "";
    public string? ApplicantCountry { get; init; }
    public string? ProjectCountry { get; init; }
    public string Status { get; init; } = "captureQueued";
    public DateTimeOffset CreatedAtUtc { get; init; }
    public DateTimeOffset UpdatedAtUtc { get; init; }
    public DateTimeOffset? ApprovedAtUtc { get; init; }
    public Guid? ApprovedBy { get; init; }
    public string? WorkflowSha256 { get; init; }
    public string? WorkerSha256 { get; init; }
    public string? ReservedUsd { get; init; }
    public string? CostUsdUpperEstimate { get; init; }
    public string MaximumRunUsd { get; init; } = "0.10";
    public string? ErrorCode { get; init; }
    public bool Reused { get; init; }
    public Guid? PreviousJobId { get; init; }
}

public sealed record EditorialCaptureBlob(byte[] Content, string ETag);
public interface IEditorialCaptureStore
{
    Task<EditorialCaptureBlob?> ReadAsync(string path, int maximumBytes, CancellationToken token);
    // null means create-only; an ETag means compare-and-swap. Never an unconditional overwrite.
    Task<bool> WriteAsync(string path, byte[] content, string? expectedETag, CancellationToken token);
    Task EnqueueAsync(Guid opportunityId, Guid jobId, string phase, CancellationToken token);
}

public sealed class EditorialCaptureException(string code) : Exception(code)
{ public string Code { get; } = code; }

public sealed record EditorialCaptureView(bool Available, decimal MaximumRunUsd, decimal MonthlyBudgetUsd,
    EditorialCaptureState? Job, bool Stale, bool CanCloseStalled, string? SourceText, JsonElement? Report);

public sealed class EditorialCaptureService(IEditorialCaptureStore store, EditorialCaptureOptions options, TimeProvider time)
{
    public static readonly JsonSerializerOptions Json = new(JsonSerializerDefaults.Web);
    private static readonly HashSet<string> Terminal = ["completed", "failed", "uncertain", "cancelled"];
    private static string JobPath(Guid id) => $"jobs/{id:D}/state.json";
    private static string LatestPath(Guid id) => $"opportunities/{id:D}/latest.json";
    private static byte[] Encode<T>(T data) => JsonSerializer.SerializeToUtf8Bytes(data, Json);
    private static T Decode<T>(EditorialCaptureBlob blob) => JsonSerializer.Deserialize<T>(blob.Content, Json)
        ?? throw new EditorialCaptureException("capture-invalid-state");
    private void RequireAvailable() { if (!options.Available(time.GetUtcNow())) throw new EditorialCaptureException("capture-disabled"); }
    private static bool Stale(EditorialCaptureState state, string source, string etag) => state.SourceUrl != source || state.BaseETag != etag;
    private bool Stalled(EditorialCaptureState state) => (state.Status is "captureProcessing" or "aiProcessing") && state.UpdatedAtUtc < time.GetUtcNow().AddMinutes(-20);
    private async Task<(EditorialCaptureState State, string ETag)> ReadJob(Guid opportunity, Guid id, CancellationToken token)
    {
        var blob = await store.ReadAsync(JobPath(id), 16_384, token) ?? throw new EditorialCaptureException("capture-not-found");
        var state = Decode<EditorialCaptureState>(blob);
        if (state.OpportunityId != opportunity || state.JobId != id || state.Version != 1) throw new EditorialCaptureException("capture-not-found");
        return (state, blob.ETag);
    }

    public async Task<EditorialCaptureView> GetAsync(Guid opportunity, string source, string etag, CancellationToken token)
    {
        var available = options.Available(time.GetUtcNow());
        // Disabled installations need no storage credentials or network access.
        if (!options.Enabled) return new(false, options.MaximumRunUsd, options.MonthlyBudgetUsd, null, false, false, null, null);
        var latest = await store.ReadAsync(LatestPath(opportunity), 1024, token);
        if (latest is null) return new(available, options.MaximumRunUsd, options.MonthlyBudgetUsd, null, false, false, null, null);
        var (state, _) = await ReadJob(opportunity, Decode<Guid>(latest), token);
        string? text = null;
        JsonElement? report = null;
        if (state.Status is "ready" or "completed")
        {
            var captured = await store.ReadAsync($"jobs/{state.JobId:D}/artifacts/capture/source.txt", 600_000, token);
            if (captured is not null) text = Encoding.UTF8.GetString(captured.Content);
        }
        if (state.Status == "completed")
        {
            var result = await store.ReadAsync($"jobs/{state.JobId:D}/artifacts/report.json", 750_000, token)
                ?? throw new EditorialCaptureException("capture-invalid-report");
            report = JsonSerializer.Deserialize<JsonElement>(result.Content, Json);
            var decisions = report.Value.GetProperty("fields").EnumerateObject().ToDictionary(f => f.Name, _ => "pending");
            var review = JsonSerializer.SerializeToElement(new { report, opportunityId = opportunity, baseETag = state.BaseETag, decisions, note = "" }, Json);
            if (!Regex.IsMatch(state.BaseETag, "^\"[0-9A-F]{16}\"$") ||
                !FundingAiReviewRules.IsValid(review, opportunity, Convert.FromHexString(state.BaseETag[1..^1]), state.SourceUrl))
                throw new EditorialCaptureException("capture-invalid-report");
        }
        return new(available, options.MaximumRunUsd, options.MonthlyBudgetUsd, state, Stale(state, source, etag), Stalled(state), text, report);
    }

    public async Task StartAsync(Guid actor, Guid opportunity, string source, string etag, int contentVersion,
        EditorialCaptureRequest request, CancellationToken token)
    {
        RequireAvailable();
        if (request.RequestId == Guid.Empty || string.IsNullOrWhiteSpace(request.Scope) || request.Scope.Length > 500 ||
            request.Scope.Any(c => char.IsControl(c) && c is not '\n' and not '\r' and not '\t') ||
            !Country(request.ApplicantCountry) || !Country(request.ProjectCountry) ||
            !Uri.TryCreate(source, UriKind.Absolute, out var uri) || uri.Scheme != "https" ||
            uri.UserInfo.Length > 0 || uri.Query.Length > 0 || uri.Fragment.Length > 0 || !uri.IsDefaultPort)
            throw new EditorialCaptureException("capture-invalid-request");
        var latest = await store.ReadAsync(LatestPath(opportunity), 1024, token);
        Guid? previous = null;
        if (latest is not null)
        {
            var current = (await ReadJob(opportunity, Decode<Guid>(latest), token)).State;
            if (current.JobId == request.RequestId)
            {
                if (current.ActorId != actor || Stale(current, source, etag) || current.Scope != request.Scope.Trim() ||
                    current.ApplicantCountry != request.ApplicantCountry || current.ProjectCountry != request.ProjectCountry)
                    throw new EditorialCaptureException("capture-conflict");
                if (current.Status == "captureQueued") await store.EnqueueAsync(opportunity, current.JobId, "capture", token);
                return;
            }
            if (!Terminal.Contains(current.Status)) throw new EditorialCaptureException("capture-already-active");
            previous = current.Status == "completed" && !current.Reused ? current.JobId : current.PreviousJobId;
        }
        // Count unique requests atomically before creating a job, including interrupted requests.
        await ReserveDaily(request.RequestId, token);
        var now = time.GetUtcNow();
        var state = new EditorialCaptureState { JobId = request.RequestId, OpportunityId = opportunity, ActorId = actor,
            SourceUrl = source, BaseETag = etag, ContentVersion = contentVersion, Scope = request.Scope.Trim(),
            ApplicantCountry = request.ApplicantCountry, ProjectCountry = request.ProjectCountry,
            CreatedAtUtc = now, UpdatedAtUtc = now, PreviousJobId = previous };
        if (!await store.WriteAsync(JobPath(state.JobId), Encode(state), null, token)) throw new EditorialCaptureException("capture-conflict");
        if (!await store.WriteAsync(LatestPath(opportunity), Encode(state.JobId), latest?.ETag, token))
            throw new EditorialCaptureException("capture-conflict");
        // Lost HTTP responses or a queue outage are recovered by redispatching this same job ID.
        await store.EnqueueAsync(opportunity, state.JobId, "capture", token);
    }

    public async Task ApproveAsync(Guid actor, Guid opportunity, Guid job, string source, string etag,
        EditorialCaptureApproval approval, CancellationToken token)
    {
        RequireAvailable();
        var (state, version) = await ReadJob(opportunity, job, token);
        await RequireLatest(opportunity, job, token);
        if (Stale(state, source, etag)) throw new EditorialCaptureException("capture-stale");
        if (!Regex.IsMatch(approval.WorkflowSha256 ?? "", "^[0-9a-f]{64}$") || approval.WorkflowSha256 != state.WorkflowSha256)
            throw new EditorialCaptureException("capture-plan-changed");
        if (state.Status == "aiQueued") { await store.EnqueueAsync(opportunity, job, "analyze", token); return; }
        if (state.Status != "ready" || state.CreatedAtUtc < time.GetUtcNow().AddHours(-24)) throw new EditorialCaptureException("capture-not-ready");
        var approved = state with { Status = "aiQueued", ApprovedBy = actor, ApprovedAtUtc = time.GetUtcNow(), UpdatedAtUtc = time.GetUtcNow() };
        if (!await store.WriteAsync(JobPath(job), Encode(approved), version, token)) throw new EditorialCaptureException("capture-conflict");
        await store.EnqueueAsync(opportunity, job, "analyze", token);
    }

    public async Task DispatchAsync(Guid opportunity, Guid job, CancellationToken token)
    {
        RequireAvailable();
        await RequireLatest(opportunity, job, token);
        var state = (await ReadJob(opportunity, job, token)).State;
        var phase = state.Status switch { "captureQueued" => "capture", "aiQueued" => "analyze", _ => throw new EditorialCaptureException("capture-not-ready") };
        await store.EnqueueAsync(opportunity, job, phase, token);
    }

    public async Task CloseAsync(Guid opportunity, Guid job, CancellationToken token)
    {
        if (!options.Enabled) throw new EditorialCaptureException("capture-disabled");
        var (state, version) = await ReadJob(opportunity, job, token);
        await RequireLatest(opportunity, job, token);
        if (state.Status is not ("ready" or "captureQueued" or "aiQueued") && !Stalled(state)) throw new EditorialCaptureException("capture-not-ready");
        var closed = state with { Status = state.Status == "aiProcessing" ? "uncertain" : "cancelled", UpdatedAtUtc = time.GetUtcNow() };
        if (!await store.WriteAsync(JobPath(job), Encode(closed), version, token)) throw new EditorialCaptureException("capture-conflict");
    }

    private async Task RequireLatest(Guid opportunity, Guid job, CancellationToken token)
    {
        var latest = await store.ReadAsync(LatestPath(opportunity), 1024, token);
        if (latest is null || Decode<Guid>(latest) != job) throw new EditorialCaptureException("capture-conflict");
    }
    private async Task ReserveDaily(Guid job, CancellationToken token)
    {
        var path = $"limits/captures/{time.GetUtcNow():yyyy-MM-dd}.json";
        for (var i = 0; i < 5; i++)
        {
            var current = await store.ReadAsync(path, 16_384, token);
            var jobs = current is null ? [] : Decode<HashSet<Guid>>(current);
            if (jobs.Contains(job)) return;
            if (jobs.Count >= options.DailyCaptureLimit) throw new EditorialCaptureException("capture-daily-limit");
            jobs.Add(job);
            if (await store.WriteAsync(path, Encode(jobs), current?.ETag, token)) return;
        }
        throw new EditorialCaptureException("capture-conflict");
    }
    private static bool Country(string? value) => value is null || Regex.IsMatch(value, "^[A-Z]{2}$");
}
