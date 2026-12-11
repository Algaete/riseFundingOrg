using System.Text.Json;
using FundingPlatform.Application.FundingOpportunities;
using FundingPlatform.Infrastructure.Persistence.Migrations;

namespace FundingPlatform.UnitTests;

public sealed class EditorialCaptureTests
{
    private const string Source = "https://foundation.example/fondo";
    private const string ETag = "\"0102030405060708\"";
    private readonly Guid opportunity = Guid.NewGuid();
    private readonly Guid actor = Guid.NewGuid();
    private readonly Clock clock = new();
    private readonly Store store = new();
    private EditorialCaptureOptions Options => new() { Enabled = true, ApprovalExpiresAtUtc = clock.Now.AddDays(1) };
    private EditorialCaptureService Service(EditorialCaptureOptions? options = null) => new(store, options ?? Options, clock);
    private static EditorialCaptureRequest Request(Guid? id = null) => new(id ?? Guid.NewGuid(), "Current grant.", "ES", "KE");
    private Task Start(EditorialCaptureService service, EditorialCaptureRequest request) => service.StartAsync(actor, opportunity, Source, ETag, 1, request, default);

    [Fact]
    public async Task Disabled_capture_does_not_access_storage_and_does_not_enqueue()
    {
        var service = Service(new());
        var view = await service.GetAsync(opportunity, Source, ETag, default);
        Assert.False(view.Available);
        await Assert.ThrowsAsync<EditorialCaptureException>(() => Start(service, Request()));
        Assert.Equal(0, store.Reads); Assert.Empty(store.Messages); Assert.Empty(store.Data);
    }

    [Fact]
    public async Task Duplicate_HTTP_requests_keep_one_job_and_one_quota_reservation()
    {
        var service = Service(); var request = Request();
        await Start(service, request); await Start(service, request);
        Assert.Equal(2, store.Messages.Count); // queue redelivery is safe; the worker claims once.
        Assert.All(store.Messages, message => Assert.Equal(request.RequestId, message.Job));
        var quota = JsonSerializer.Deserialize<Guid[]>(store.Data.Single(x => x.Key.StartsWith("limits/")).Value.Content)!;
        Assert.Single(quota);
        var view = await service.GetAsync(opportunity, Source, ETag, default);
        Assert.Equal("captureQueued", view.Job!.Status); Assert.Null(view.Report);
    }

    [Fact]
    public async Task Another_capture_cannot_replace_a_job_in_progress()
    {
        var service = Service(); await Start(service, Request());
        var error = await Assert.ThrowsAsync<EditorialCaptureException>(() => Start(service, Request()));
        Assert.Equal("capture-already-active", error.Code); Assert.Single(store.Messages);
    }

    [Theory]
    [InlineData("http://foundation.example/a", "ES")]
    [InlineData("https://user:pass@foundation.example/a", "ES")]
    [InlineData("https://foundation.example/a?key=x", "ES")]
    [InlineData("https://foundation.example/a#section", "ES")]
    [InlineData("https://foundation.example/a", "Chile")]
    public async Task Invalid_source_or_country_is_rejected_before_quota_or_dispatch(string source, string country)
    {
        await Assert.ThrowsAsync<EditorialCaptureException>(() => Service().StartAsync(actor, opportunity, source, ETag, 1,
            Request() with { ApplicantCountry = country }, default));
        Assert.Empty(store.Data); Assert.Empty(store.Messages);
    }

    [Theory]
    [InlineData("not-ready")]
    [InlineData("different-source")]
    [InlineData("different-version")]
    [InlineData("different-plan")]
    [InlineData("expired")]
    public async Task Approval_requires_ready_unchanged_source_version_plan_and_recent_capture(string scenario)
    {
        var service = Service(); var request = Request(); await Start(service, request);
        var state = store.State(request.RequestId);
        store.SetState(state with { Status = scenario == "not-ready" ? "captureQueued" : "ready", WorkflowSha256 = new('a', 64),
            CreatedAtUtc = scenario == "expired" ? clock.Now.AddHours(-25) : clock.Now });
        await Assert.ThrowsAsync<EditorialCaptureException>(() => service.ApproveAsync(actor, opportunity, request.RequestId,
            scenario == "different-source" ? Source + "/different" : Source, scenario == "different-version" ? "\"0000000000000002\"" : ETag,
            new(scenario == "different-plan" ? new('b', 64) : new('a', 64)), default));
        Assert.Single(store.Messages);
    }

    [Fact]
    public async Task Explicit_approval_queues_only_the_prepared_job_and_records_actor_and_time()
    {
        var service = Service(); var request = Request(); await Start(service, request);
        store.SetState(store.State(request.RequestId) with { Status = "ready", WorkflowSha256 = new('a', 64) });
        await service.ApproveAsync(actor, opportunity, request.RequestId, Source, ETag, new(new('a', 64)), default);
        var state = store.State(request.RequestId);
        Assert.Equal("aiQueued", state.Status); Assert.Equal(actor, state.ApprovedBy); Assert.Equal(clock.Now, state.ApprovedAtUtc);
        Assert.Equal("analyze", store.Messages.Last().Phase);
        await service.ApproveAsync(actor, opportunity, request.RequestId, Source, ETag, new(new('a', 64)), default);
        Assert.Equal(3, store.Messages.Count);
    }

    [Fact]
    public async Task Cancellation_of_active_paid_work_is_blocked_until_the_replica_timeout_has_passed()
    {
        var service = Service(); var request = Request(); await Start(service, request);
        store.SetState(store.State(request.RequestId) with { Status = "aiProcessing" });
        await Assert.ThrowsAsync<EditorialCaptureException>(() => service.CloseAsync(opportunity, request.RequestId, default));
        clock.Now += TimeSpan.FromMinutes(21);
        Assert.True((await service.GetAsync(opportunity, Source, ETag, default)).CanCloseStalled);
        await service.CloseAsync(opportunity, request.RequestId, default);
        Assert.Equal("uncertain", store.State(request.RequestId).Status);
    }

    [Fact]
    public async Task Daily_limit_counts_unique_attempts_even_when_cancelled()
    {
        var service = Service(Options with { DailyCaptureLimit = 2 });
        for (var i = 0; i < 2; i++) { var request = Request(); await Start(service, request); await service.CloseAsync(opportunity, request.RequestId, default); }
        var error = await Assert.ThrowsAsync<EditorialCaptureException>(() => Start(service, Request()));
        Assert.Equal("capture-daily-limit", error.Code); Assert.Equal(2, store.Messages.Count);
    }

    [Fact]
    public async Task Reused_reports_point_to_the_completed_primary_for_future_captures()
    {
        var service = Service(); var request = Request(); var primary = Guid.NewGuid(); await Start(service, request);
        store.SetState(store.State(request.RequestId) with { Status = "completed", Reused = true, PreviousJobId = primary });
        var next = Request(); await Start(service, next);
        Assert.Equal(primary, store.State(next.RequestId).PreviousJobId);
    }

    [Fact]
    public async Task Completed_report_is_verified_and_bound_without_updating_editorial_fields()
    {
        var service = Service(); var request = Request(); await Start(service, request);
        store.SetState(store.State(request.RequestId) with { Status = "completed" });
        var report = File.ReadAllBytes(Path.Combine(SolutionRootLocator.Find(AppContext.BaseDirectory), "database/Evaluation/editorial-review.synthetic.json"));
        await store.WriteAsync($"jobs/{request.RequestId:D}/artifacts/report.json", report, null, default);
        var view = await service.GetAsync(opportunity, Source, ETag, default);
        Assert.NotNull(view.Report); Assert.False(view.Stale); Assert.Single(store.Messages);
        Assert.True((await service.GetAsync(opportunity, Source, "\"0000000000000002\"", default)).Stale);
        store.Data[$"jobs/{request.RequestId:D}/artifacts/report.json"] = new("{}"u8.ToArray(), "changed");
        await Assert.ThrowsAsync<KeyNotFoundException>(() => service.GetAsync(opportunity, Source, ETag, default));
    }

    private sealed class Clock : TimeProvider
    {
        public DateTimeOffset Now { get; set; } = new(2026, 12, 11, 12, 0, 0, TimeSpan.Zero);
        public override DateTimeOffset GetUtcNow() => Now;
    }
    private sealed class Store : IEditorialCaptureStore
    {
        public Dictionary<string, EditorialCaptureBlob> Data { get; } = [];
        public List<(Guid Job, string Phase)> Messages { get; } = [];
        public int Reads;
        private int sequence;
        public Task<EditorialCaptureBlob?> ReadAsync(string path, int maximumBytes, CancellationToken token)
        {
            Reads++; Data.TryGetValue(path, out var value);
            if (value?.Content.Length > maximumBytes) throw new EditorialCaptureException("capture-invalid-state");
            return Task.FromResult(value);
        }
        public Task<bool> WriteAsync(string path, byte[] content, string? expectedETag, CancellationToken token)
        {
            if ((Data.TryGetValue(path, out var old) ? old.ETag : null) != expectedETag) return Task.FromResult(false);
            Data[path] = new(content, (++sequence).ToString()); return Task.FromResult(true);
        }
        public Task EnqueueAsync(Guid opportunityId, Guid jobId, string phase, CancellationToken token)
        { Messages.Add((jobId, phase)); return Task.CompletedTask; }
        public EditorialCaptureState State(Guid job) => JsonSerializer.Deserialize<EditorialCaptureState>(Data[$"jobs/{job:D}/state.json"].Content, EditorialCaptureService.Json)!;
        public void SetState(EditorialCaptureState state) => Data[$"jobs/{state.JobId:D}/state.json"] = new(JsonSerializer.SerializeToUtf8Bytes(state, EditorialCaptureService.Json), (++sequence).ToString());
    }
}
