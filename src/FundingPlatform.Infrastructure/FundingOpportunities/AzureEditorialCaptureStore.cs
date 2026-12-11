using Azure;
using Azure.Core;
using Azure.Storage.Blobs;
using Azure.Storage.Blobs.Models;
using Azure.Storage.Queues;
using FundingPlatform.Application.FundingOpportunities;
using FundingPlatform.Infrastructure.Configuration;
using Microsoft.Extensions.Hosting;

namespace FundingPlatform.Infrastructure.FundingOpportunities;

public sealed class AzureEditorialCaptureStore(EditorialCaptureOptions options, IHostEnvironment environment) : IEditorialCaptureStore
{
    public const string ContainerName = "editorial-captures";
    public const string QueueName = "editorial-captures";
    private BlobContainerClient? blobs;
    private QueueClient? queue;
    private TokenCredential Credential() => AzureRuntimeCredentialFactory.Create(
        Guid.TryParse(options.ManagedIdentityClientId, out var id) ? id : null, environment.EnvironmentName);
    public static bool ValidEndpoint(string value, string service) => Uri.TryCreate(value, UriKind.Absolute, out var uri) &&
        uri.Scheme == "https" && uri.IsDefaultPort && uri.UserInfo.Length == 0 && uri.AbsolutePath == "/" &&
        uri.Query.Length == 0 && uri.Fragment.Length == 0 &&
        System.Text.RegularExpressions.Regex.IsMatch(uri.Host, "^[a-z0-9]{3,24}\\." + service + "\\.core\\.windows\\.net$");
    private BlobContainerClient Blobs => blobs ??= new BlobContainerClient(
        new Uri(options.BlobServiceUri.TrimEnd('/') + "/" + ContainerName), Credential(),
        new BlobClientOptions { Retry = { MaxRetries = 2, NetworkTimeout = TimeSpan.FromSeconds(15) } });
    private QueueClient Queue => queue ??= new QueueClient(
        new Uri(options.QueueServiceUri.TrimEnd('/') + "/" + QueueName), Credential(),
        new QueueClientOptions { Retry = { MaxRetries = 2, NetworkTimeout = TimeSpan.FromSeconds(15) } });

    public async Task<EditorialCaptureBlob?> ReadAsync(string path, int maximumBytes, CancellationToken token)
    {
        try
        {
            var blob = Blobs.GetBlobClient(path);
            var properties = await blob.GetPropertiesAsync(cancellationToken: token);
            if (properties.Value.ContentLength > maximumBytes) throw new EditorialCaptureException("capture-invalid-state");
            // Read exactly the version whose size was checked.
            var response = await blob.DownloadStreamingAsync(new BlobDownloadOptions
            { Conditions = new BlobRequestConditions { IfMatch = properties.Value.ETag } }, token);
            await using var stream = response.Value.Content;
            using var output = new MemoryStream();
            var buffer = new byte[16_384];
            while (true)
            {
                var count = await stream.ReadAsync(buffer, token);
                if (count == 0) break;
                if (output.Length + count > maximumBytes) throw new EditorialCaptureException("capture-invalid-state");
                output.Write(buffer, 0, count);
            }
            return new(output.ToArray(), properties.Value.ETag.ToString());
        }
        catch (RequestFailedException error) when (error.Status == 404) { return null; }
        catch (RequestFailedException error) when (error.Status == 412) { throw new EditorialCaptureException("capture-conflict"); }
    }

    public async Task<bool> WriteAsync(string path, byte[] content, string? expectedETag, CancellationToken token)
    {
        try
        {
            await Blobs.GetBlobClient(path).UploadAsync(BinaryData.FromBytes(content), new BlobUploadOptions
            {
                HttpHeaders = new BlobHttpHeaders { ContentType = "application/json", CacheControl = "no-store" },
                Conditions = expectedETag is null ? new BlobRequestConditions { IfNoneMatch = ETag.All }
                    : new BlobRequestConditions { IfMatch = new ETag(expectedETag) }
            }, token);
            return true;
        }
        catch (RequestFailedException error) when (error.Status is 409 or 412) { return false; }
    }

    public async Task EnqueueAsync(Guid opportunityId, Guid jobId, string phase, CancellationToken token)
    {
        var message = System.Text.Json.JsonSerializer.Serialize(new { version = 1, opportunityId, jobId, phase }, EditorialCaptureService.Json);
        await Queue.SendMessageAsync(message, timeToLive: TimeSpan.FromHours(1), cancellationToken: token);
    }
}
