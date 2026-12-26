using FundingPlatform.Core.ProjectAssets;

namespace FundingPlatform.Application.ProjectAssets;

public sealed record ProjectAssetCreateResult(
    ProjectAssetOutcome Outcome,
    string Code,
    Guid? IntentPublicId = null,
    ProjectAssetKind? Kind = null,
    ProjectAssetUploadIntentStatus? Status = null,
    DateTimeOffset? ExpiresAtUtc = null,
    long MaxContentLength = 0,
    Uri? UploadUri = null,
    IReadOnlyDictionary<string, string>? RequiredHeaders = null,
    string? CompletionToken = null,
    byte[]? IntentRowVersion = null,
    byte[]? ProjectRowVersion = null,
    IReadOnlyDictionary<string, string[]>? Errors = null)
{
    public static ProjectAssetCreateResult Disabled() => new(
        ProjectAssetOutcome.Disabled, "project-assets-disabled");

    public static ProjectAssetCreateResult Invalid(
        long maximum,
        IReadOnlyDictionary<string, string[]> errors) => new(
        ProjectAssetOutcome.ValidationFailed,
        "invalid-asset",
        MaxContentLength: maximum,
        Errors: errors);

    public static ProjectAssetCreateResult FromMutation(
        ProjectAssetMutation mutation,
        long maximum) => new(
        ProjectAssetResults.MapCreateCode(mutation.Code),
        mutation.Code,
        mutation.IntentPublicId,
        Status: mutation.IntentStatus,
        ExpiresAtUtc: mutation.ExpiresAtUtc,
        MaxContentLength: maximum,
        IntentRowVersion: mutation.IntentRowVersion,
        ProjectRowVersion: mutation.ProjectRowVersion);
}

public sealed record ProjectAssetReadResult<T>(
    ProjectAssetOutcome Outcome,
    string Code,
    T? Value = default)
{
    public static ProjectAssetReadResult<T> Disabled() => new(
        ProjectAssetOutcome.Disabled, "project-assets-disabled");
}

public sealed record ProjectAssetContentResult(
    ProjectAssetOutcome Outcome,
    string Code,
    ProjectAssetTrustedContent? Claim = null,
    ProjectAssetBlobRead? Content = null);

internal static class ProjectAssetResults
{
    public static ProjectAssetCreateResult CreateDataFailure(
        ProjectAssetDataException exception,
        long maximum) => exception.DatabaseErrorNumber switch
        {
            55602 => new ProjectAssetCreateResult(
                ProjectAssetOutcome.Forbidden, "forbidden", MaxContentLength: maximum),
            55603 or 55604 => new ProjectAssetCreateResult(
                ProjectAssetOutcome.NotFound, "project-not-found", MaxContentLength: maximum),
            _ => new ProjectAssetCreateResult(
                ProjectAssetOutcome.Unavailable, "database-unavailable", MaxContentLength: maximum)
        };

    public static ProjectAssetOperationResult OperationDataFailure(
        ProjectAssetDataException exception,
        Guid? intentPublicId = null,
        Guid? assetPublicId = null) => exception.DatabaseErrorNumber switch
        {
            55602 => new ProjectAssetOperationResult(
                ProjectAssetOutcome.Forbidden, "forbidden", intentPublicId,
                AssetPublicId: assetPublicId),
            55603 or 55604 => new ProjectAssetOperationResult(
                ProjectAssetOutcome.NotFound, "not-found", intentPublicId,
                AssetPublicId: assetPublicId),
            55605 => new ProjectAssetOperationResult(
                ProjectAssetOutcome.Conflict, "project-etag-conflict", intentPublicId,
                AssetPublicId: assetPublicId),
            _ => new ProjectAssetOperationResult(
                ProjectAssetOutcome.Unavailable, "database-unavailable", intentPublicId,
                AssetPublicId: assetPublicId)
        };

    public static ProjectAssetOperationResult StorageFailure(
        ProjectAssetStorageException exception,
        Guid intentPublicId) => new(
        exception.Code == "blob-not-found"
            ? ProjectAssetOutcome.Conflict
            : ProjectAssetOutcome.Unavailable,
        exception.Code,
        IntentPublicId: intentPublicId);

    public static ProjectAssetReadResult<T> ReadDataFailure<T>(
        ProjectAssetDataException exception) => exception.DatabaseErrorNumber switch
        {
            55602 => new ProjectAssetReadResult<T>(ProjectAssetOutcome.Forbidden, "forbidden"),
            55603 or 55604 => new ProjectAssetReadResult<T>(ProjectAssetOutcome.NotFound, "not-found"),
            _ => new ProjectAssetReadResult<T>(
                ProjectAssetOutcome.Unavailable, "database-unavailable")
        };

    public static ProjectAssetOperationResult FromMutation(ProjectAssetMutation mutation) => new(
        mutation.Succeeded ? MapSuccessfulMutation(mutation) : MapCode(mutation.Code),
        mutation.Code,
        mutation.IntentPublicId,
        mutation.IntentStatus,
        mutation.AssetPublicId,
        mutation.StorageStatus,
        mutation.ScanStatus,
        mutation.ScanProvider,
        mutation.IntentRowVersion,
        mutation.AssetRowVersion,
        mutation.ProjectRowVersion,
        mutation.WasReplay);

    private static ProjectAssetOutcome MapSuccessfulMutation(ProjectAssetMutation mutation) =>
        mutation.ScanStatus == ProjectAssetScanStatus.Pending &&
        (mutation.StorageStatus is ProjectAssetStorageStatus.AwaitingQuarantine or
            ProjectAssetStorageStatus.Quarantined)
            ? ProjectAssetOutcome.Processing
            : ProjectAssetOutcome.Success;

    public static ProjectAssetOutcome MapCode(string code) => code switch
    {
        "project-assets-disabled" => ProjectAssetOutcome.Disabled,
        "project-not-found" or "asset-not-found" or "asset-deleted" or
            "upload-intent-not-found" or "not-found" or "invalid-token" or
            "content-unavailable" => ProjectAssetOutcome.NotFound,
        "forbidden" or "organization-admin-required" => ProjectAssetOutcome.Forbidden,
        "upload-intent-expired" or "expired" => ProjectAssetOutcome.Expired,
        "project-content-frozen" or "invalid-project-state" or "project-not-editable" =>
            ProjectAssetOutcome.InvalidState,
        "project-etag-conflict" or "asset-etag-conflict" or "etag-conflict" or
            "etag-mismatch" or "finalize-conflict" or "finalize-limit-reached" or
            "invalid-transition" or "invalid-state" or "content-conflict" or
            "completion-conflict" or "lease-conflict" or "lease-expired" or
            "asset-order-conflict" or "provider-event-conflict" or
            "trusted-destination-mismatch" or "provider-mismatch" or "hash-mismatch" or
            "rejected" => ProjectAssetOutcome.Conflict,
        "finalizing" or "finalize-busy" or "scan-pending" or "defender-result-pending" =>
            ProjectAssetOutcome.Processing,
        "invalid-asset" or "invalid-intent" or "invalid-order" or "invalid-metadata" or
            "invalid-lease" or "invalid-receipt" or "invalid-scan-result" or
            "verification-mismatch" or "asset-limit" or "image-limit" or
            "document-limit" or "pending-intent-limit" or "project-byte-limit" or
            "cover-alt-required" or "cover-image-required" or "cover-requires-image" or
            "cover-image-not-ready" =>
            ProjectAssetOutcome.ValidationFailed,
        _ => ProjectAssetOutcome.Unavailable
    };

    public static ProjectAssetOperationResult FromWork(
        ProjectAssetOutcome outcome,
        ProjectAssetFinalizeWork work,
        string? code = null) => new(
        outcome,
        code ?? work.Code,
        work.IntentPublicId,
        work.IntentStatus,
        work.AssetPublicId,
        work.StorageStatus,
        work.ScanStatus,
        work.ScanProvider,
        work.IntentRowVersion,
        work.AssetRowVersion,
        work.ProjectRowVersion,
        WasReplay: work.WasReplay);

    public static ProjectAssetOperationResult DisabledOperation(
        Guid? intentPublicId = null,
        Guid? assetPublicId = null) => new(
        ProjectAssetOutcome.Disabled,
        "project-assets-disabled",
        IntentPublicId: intentPublicId,
        AssetPublicId: assetPublicId);

    // Creation has a narrower set of valid failures than finalization and editing.
    public static ProjectAssetOutcome MapCreateCode(string code) => code switch
    {
        "project-not-found" or "asset-not-found" or "asset-deleted" or
            "upload-intent-not-found" or "not-found" => ProjectAssetOutcome.NotFound,
        "forbidden" or "organization-admin-required" => ProjectAssetOutcome.Forbidden,
        "upload-intent-expired" or "expired" => ProjectAssetOutcome.Expired,
        "project-content-frozen" or "invalid-project-state" or "project-not-editable" =>
            ProjectAssetOutcome.InvalidState,
        "project-etag-conflict" or "asset-etag-conflict" or "invalid-transition" or
            "etag-conflict" or "etag-mismatch" or "completion-conflict" or
            "lease-conflict" or "lease-expired" or "asset-order-conflict" =>
            ProjectAssetOutcome.Conflict,
        "invalid-asset" or "asset-limit" or "image-limit" or "document-limit" or
            "pending-intent-limit" or "project-byte-limit" or "cover-image-not-ready" =>
            ProjectAssetOutcome.ValidationFailed,
        _ => ProjectAssetOutcome.Unavailable
    };
}
