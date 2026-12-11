using System.Net;
using System.Net.Http.Json;
using System.Text.Json;
using FundingPlatform.Application.FundingOpportunities;
using FundingPlatform.Core.Identity;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.DependencyInjection.Extensions;

namespace FundingPlatform.IntegrationTests;

public sealed partial class FundingEditorialEndpointTests
{
    private readonly CaptureStore captureStore = new();
    private static string CapturePath => $"/api/v1/admin/funding-opportunities/{OpportunityId}/source-capture";
    private void ConfigureCapture(IServiceCollection services)
    {
        services.RemoveAll<IEditorialCaptureStore>();
        services.RemoveAll<EditorialCaptureOptions>();
        services.AddSingleton<IEditorialCaptureStore>(captureStore);
        services.AddSingleton(new EditorialCaptureOptions { Enabled = true, ApprovalExpiresAtUtc = DateTimeOffset.UtcNow.AddDays(1) });
    }

    [Theory]
    [InlineData("GET", "")]
    [InlineData("POST", "")]
    [InlineData("POST", "/dddddddd-dddd-dddd-dddd-dddddddddddd/approve")]
    [InlineData("POST", "/dddddddd-dddd-dddd-dddd-dddddddddddd/dispatch")]
    [InlineData("POST", "/dddddddd-dddd-dddd-dddd-dddddddddddd/close")]
    public async Task Capture_requires_admin_and_recent_mfa_before_storage(string method, string suffix)
    {
        using var anonymous = await client.SendAsync(new HttpRequestMessage(new HttpMethod(method), CapturePath + suffix));
        Assert.Equal(HttpStatusCode.Unauthorized, anonymous.StatusCode);
        foreach (var (role, mfa, time) in new[] { (PlatformRoles.Admin, false, DateTimeOffset.UtcNow),
            ("OrganizationOwner", true, DateTimeOffset.UtcNow), (PlatformRoles.Admin, true, DateTimeOffset.UtcNow.AddMinutes(-61)) })
        {
            using var request = AuthenticatedRequest(new HttpMethod(method), CapturePath + suffix, role, mfa, time);
            using var response = await client.SendAsync(request);
            Assert.Equal(HttpStatusCode.Forbidden, response.StatusCode);
        }
        Assert.Empty(captureStore.Values);
        Assert.Empty(captureStore.Messages);
    }

    [Theory]
    [InlineData(null, 428)]
    [InlineData(NextETag, 412)]
    public async Task Capture_requires_saved_record_version_without_creating_work(string? etag, int status)
    {
        opportunities.Details = TranslationOriginal();
        using var request = CaptureRequest(etag, Guid.NewGuid());
        using var response = await client.SendAsync(request);
        Assert.Equal(status, (int)response.StatusCode);
        Assert.Empty(captureStore.Values);
    }

    [Fact]
    public async Task Capture_http_retry_preserves_job_and_cannot_analyze_before_capture_or_modify_record()
    {
        opportunities.Details = TranslationOriginal();
        var job = Guid.NewGuid();
        for (var i = 0; i < 2; i++)
        {
            using var request = CaptureRequest(CurrentETag, job);
            using var response = await client.SendAsync(request);
            Assert.Equal(HttpStatusCode.Accepted, response.StatusCode);
            Assert.Contains("no-store", response.Headers.CacheControl?.ToString());
        }
        Assert.Equal(3, captureStore.Values.Count); // quota, state, latest pointer
        Assert.Equal(2, captureStore.Messages.Count);
        Assert.All(captureStore.Messages, message => Assert.Equal((OpportunityId, job, "capture"), message));
        using var approve = AuthenticatedRequest(HttpMethod.Post, CapturePath + $"/{job}/approve", PlatformRoles.Admin, true);
        approve.Headers.TryAddWithoutValidation("If-Match", CurrentETag);
        approve.Content = JsonContent.Create(new EditorialCaptureApproval(new string('a', 64)));
        using var rejected = await client.SendAsync(approve);
        Assert.Equal(HttpStatusCode.Conflict, rejected.StatusCode);
        using var get = AuthenticatedRequest(HttpMethod.Get, CapturePath, PlatformRoles.Admin, true);
        using var responseGet = await client.SendAsync(get);
        using var body = JsonDocument.Parse(await responseGet.Content.ReadAsStringAsync());
        Assert.Equal("captureQueued", body.RootElement.GetProperty("job").GetProperty("status").GetString());
        Assert.Equal(opportunities.Details.Data.SourceUrl, body.RootElement.GetProperty("job").GetProperty("sourceUrl").GetString());
        Assert.Null(opportunities.LastWrittenData);
        Assert.Equal(2, captureStore.Messages.Count);
    }

    private static HttpRequestMessage CaptureRequest(string? etag, Guid job)
    {
        var request = AuthenticatedRequest(HttpMethod.Post, CapturePath, PlatformRoles.Admin, true);
        if (etag is not null) request.Headers.TryAddWithoutValidation("If-Match", etag);
        request.Content = JsonContent.Create(new EditorialCaptureRequest(job, "Review the current grant", "ES", "KE"));
        return request;
    }
    private sealed class CaptureStore : IEditorialCaptureStore
    {
        public Dictionary<string, EditorialCaptureBlob> Values { get; } = [];
        public List<(Guid, Guid, string)> Messages { get; } = [];
        public Task<EditorialCaptureBlob?> ReadAsync(string path, int maximumBytes, CancellationToken token) => Task.FromResult(Values.GetValueOrDefault(path));
        public Task<bool> WriteAsync(string path, byte[] content, string? expectedETag, CancellationToken token)
        {
            if (Values.GetValueOrDefault(path)?.ETag != expectedETag) return Task.FromResult(false);
            Values[path] = new(content, Guid.NewGuid().ToString());
            return Task.FromResult(true);
        }
        public Task EnqueueAsync(Guid opportunity, Guid job, string phase, CancellationToken token)
        { Messages.Add((opportunity, job, phase)); return Task.CompletedTask; }
    }
}
