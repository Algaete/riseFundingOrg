using System.Security.Cryptography;
using System.Text;
using FundingPlatform.Application.SourceDocuments;
using FundingPlatform.Core.ProjectAssets;
using FundingPlatform.Core.Validation;
using static FundingPlatform.Application.ProjectAssets.ProjectAssetResults;
using static FundingPlatform.Application.ProjectAssets.ProjectAssetValidation;

namespace FundingPlatform.Application.ProjectAssets;

internal sealed class ProjectAssetScanService(
    IProjectAssetRepository repository,
    IProjectAssetBlobStore blobStore,
    IProjectAssetContentInspector inspector,
    IProjectAssetScanner scanner,
    IProjectAssetTrustedContentPromoter promoter,
    ProjectAssetPolicy policy)
{
    public async Task<ProjectAssetOperationResult> ResumeCompletedAsync(
        Guid userPublicId,
        Guid organizationPublicId,
        Guid projectPublicId,
        ProjectAssetFinalizeWork work,
        CancellationToken cancellationToken)
    {
        if (work.AssetPublicId is null || work.AssetRowVersion is not { Length: 8 })
            return FromWork(ProjectAssetOutcome.Conflict, work, "invalid-completed-work");
        if (work.StorageStatus == ProjectAssetStorageStatus.Trusted &&
            work.ScanStatus == ProjectAssetScanStatus.Clean)
            return FromWork(ProjectAssetOutcome.Success, work, "ready");
        if (work.ScanStatus is ProjectAssetScanStatus.Malicious or
            ProjectAssetScanStatus.Failed or ProjectAssetScanStatus.TimedOut)
            return FromWork(ProjectAssetOutcome.Success, work, "scan-finished");
        if (work.IncomingLocation is null || work.QuarantineLocation is null ||
            work.TrustedLocation is null || work.ActualContentLength is null ||
            work.ContentHash is not { Length: 32 } ||
            string.IsNullOrWhiteSpace(work.VerifiedMimeType))
            return FromWork(ProjectAssetOutcome.Conflict, work, "invalid-resume-work");

        if (work.StorageStatus == ProjectAssetStorageStatus.AwaitingQuarantine)
        {
            await using var source = await blobStore.OpenReadAsync(
                work.IncomingLocation, null, cancellationToken);
            var inspection = await inspector.InspectAsync(
                work.Kind,
                source,
                work.ActualContentLength.Value,
                MaximumFor(policy, work.Kind),
                policy.MaxImagePixels,
                cancellationToken);
            if (!inspection.IsValid || inspection.ContentHash is null ||
                !CryptographicOperations.FixedTimeEquals(inspection.ContentHash, work.ContentHash) ||
                !string.Equals(inspection.VerifiedMimeType, work.VerifiedMimeType,
                    StringComparison.OrdinalIgnoreCase))
                return FromWork(ProjectAssetOutcome.Conflict, work, "resume-content-conflict");
            return await QuarantineAndScanAsync(
                userPublicId,
                organizationPublicId,
                projectPublicId,
                work.Kind,
                work.IncomingLocation,
                source.ETag,
                work.QuarantineLocation,
                work.TrustedLocation,
                work.AssetPublicId.Value,
                work.AssetRowVersion,
                work.VerifiedMimeType,
                work.ActualContentLength.Value,
                work.ContentHash,
                null,
                cancellationToken,
                wasReplay: true);
        }

        if (work.StorageStatus != ProjectAssetStorageStatus.Quarantined ||
            string.IsNullOrWhiteSpace(work.QuarantineBlobETag))
            return FromWork(ProjectAssetOutcome.Conflict, work, "invalid-storage-state");
        return await ObserveAndApplyScanAsync(
            work.AssetPublicId.Value,
            work.Kind,
            work.QuarantineLocation,
            work.TrustedLocation,
            new ProjectAssetBlobReceipt(
                work.QuarantineBlobETag, work.QuarantineBlobVersionId),
            work.VerifiedMimeType,
            work.ActualContentLength.Value,
            work.ContentHash,
            null,
            cancellationToken,
            wasReplay: true);
    }

    public async Task<ProjectAssetOperationResult> QuarantineAndScanAsync(
        Guid userPublicId,
        Guid organizationPublicId,
        Guid projectPublicId,
        ProjectAssetKind kind,
        ProtectedProjectAssetBlobLocation incomingLocation,
        string incomingETag,
        ProtectedProjectAssetBlobLocation quarantineLocation,
        ProtectedProjectAssetBlobLocation trustedLocation,
        Guid assetPublicId,
        byte[] assetRowVersion,
        string mimeType,
        long contentLength,
        byte[] contentHash,
        byte[]? projectRowVersion,
        CancellationToken cancellationToken,
        bool wasReplay = false)
    {
        var receipt = await blobStore.EnsureCopyAsync(
            incomingLocation,
            incomingETag,
            quarantineLocation,
            mimeType,
            contentLength,
            contentHash,
            cancellationToken);
        var marked = await repository.MarkQuarantinedAsync(
            userPublicId,
            organizationPublicId,
            projectPublicId,
            assetPublicId,
            assetRowVersion,
            receipt,
            cancellationToken);
        if (!marked.Succeeded || marked.AssetRowVersion is not { Length: 8 })
            return FromMutation(marked);
        await DeleteBestEffortAsync(incomingLocation, incomingETag);
        return await ObserveAndApplyScanAsync(
            assetPublicId,
            kind,
            quarantineLocation,
            trustedLocation,
            receipt,
            mimeType,
            contentLength,
            contentHash,
            marked.ProjectRowVersion ?? projectRowVersion,
            cancellationToken,
            wasReplay);
    }

    private async Task<ProjectAssetOperationResult> ObserveAndApplyScanAsync(
        Guid assetPublicId,
        ProjectAssetKind kind,
        ProtectedProjectAssetBlobLocation quarantineLocation,
        ProtectedProjectAssetBlobLocation trustedLocation,
        ProjectAssetBlobReceipt quarantineReceipt,
        string mimeType,
        long contentLength,
        byte[] contentHash,
        byte[]? projectRowVersion,
        CancellationToken cancellationToken,
        bool wasReplay = false)
    {
        var observation = await scanner.ObserveAsync(
            assetPublicId, quarantineLocation, quarantineReceipt.ETag, cancellationToken);
        if (observation.IsPending)
            return new ProjectAssetOperationResult(
                ProjectAssetOutcome.Processing,
                observation.ResultCode,
                AssetPublicId: assetPublicId,
                StorageStatus: ProjectAssetStorageStatus.Quarantined,
                ScanStatus: ProjectAssetScanStatus.Pending,
                ScanProvider: policy.ScanProvider,
                ProjectRowVersion: projectRowVersion,
                WasReplay: wasReplay);

        ProjectAssetTrustedBlob? trustedContent = null;
        var effectiveStatus = observation.Status;
        var effectiveResultCode = observation.ResultCode;
        if (observation.Status == ProjectAssetScanStatus.Clean)
        {
            var promotion = await promoter.PromoteAsync(
                new ProjectAssetTrustedContentRequest(
                    kind,
                    quarantineLocation,
                    quarantineReceipt.ETag,
                    trustedLocation,
                    mimeType,
                    contentLength,
                    contentHash,
                    MaximumFor(policy, kind),
                    policy.MaxImagePixels),
                cancellationToken);
            if (promotion.IsRetryable)
                return new ProjectAssetOperationResult(
                    ProjectAssetOutcome.Unavailable,
                    promotion.Code,
                    AssetPublicId: assetPublicId,
                    StorageStatus: ProjectAssetStorageStatus.Quarantined,
                    ScanStatus: ProjectAssetScanStatus.Pending,
                    ScanProvider: policy.ScanProvider,
                    ProjectRowVersion: projectRowVersion,
                    WasReplay: wasReplay);
            if (!promotion.Succeeded)
            {
                if (!IsSanitizationRejectionCode(promotion.Code) ||
                    promotion.Content is not null)
                    return new ProjectAssetOperationResult(
                        ProjectAssetOutcome.Unavailable,
                        "trusted-promotion-materialization-invalid",
                        AssetPublicId: assetPublicId,
                        StorageStatus: ProjectAssetStorageStatus.Quarantined,
                        ScanStatus: ProjectAssetScanStatus.Pending,
                        ScanProvider: policy.ScanProvider,
                        ProjectRowVersion: projectRowVersion,
                        WasReplay: wasReplay);
                effectiveStatus = ProjectAssetScanStatus.Failed;
                effectiveResultCode = promotion.Code;
            }
            else if (promotion.Content is null ||
                     !SameLocation(promotion.Content.Location, trustedLocation) ||
                     !BlobETagNormalizer.TryNormalize(
                         promotion.Content.Receipt.ETag, out _) ||
                     !ProjectAssetTrustedContentRules.IsValid(
                         kind,
                         promotion.Content.Manifest,
                         mimeType,
                         contentLength,
                         contentHash,
                         MaximumFor(policy, kind),
                         policy.MaxImagePixels))
            {
                return new ProjectAssetOperationResult(
                    ProjectAssetOutcome.Unavailable,
                    "trusted-promotion-materialization-invalid",
                    AssetPublicId: assetPublicId,
                    StorageStatus: ProjectAssetStorageStatus.Quarantined,
                    ScanStatus: ProjectAssetScanStatus.Pending,
                    ScanProvider: policy.ScanProvider,
                    ProjectRowVersion: projectRowVersion,
                    WasReplay: wasReplay);
            }
            else
            {
                trustedContent = promotion.Content;
            }
        }

        var payloadHash = SHA256.HashData(Encoding.UTF8.GetBytes(
            $"{assetPublicId:D}\n{observation.ObservationKey}\n{observation.ResultCode}\n" +
            $"{observation.Status}\n{quarantineReceipt.ETag}"));
        var mutation = await repository.ApplyScanResultAsync(
            assetPublicId,
            policy.ScanProvider,
            observation.ObservationKey,
            payloadHash,
            quarantineReceipt.ETag,
            contentHash,
            effectiveStatus,
            effectiveResultCode,
            trustedContent,
            observation.ObservedAtUtc,
            cancellationToken,
            observation.Status,
            observation.ResultCode);

        if (trustedContent is not null &&
            mutation.ScanStatus != ProjectAssetScanStatus.Clean)
        {
            var removed = await DeleteTrustedAndVerifyAsync(
                trustedContent, CancellationToken.None);
            if (!removed)
                return new ProjectAssetOperationResult(
                    ProjectAssetOutcome.Unavailable,
                    "trusted-promotion-cleanup-incomplete",
                    AssetPublicId: assetPublicId,
                    StorageStatus: mutation.StorageStatus,
                    ScanStatus: mutation.ScanStatus,
                    ScanProvider: mutation.ScanProvider,
                    AssetRowVersion: mutation.AssetRowVersion,
                    ProjectRowVersion: mutation.ProjectRowVersion ?? projectRowVersion,
                    WasReplay: mutation.WasReplay || wasReplay);
        }
        var result = FromMutation(mutation);
        return result with
        {
            ProjectRowVersion = result.ProjectRowVersion ?? projectRowVersion,
            WasReplay = result.WasReplay || wasReplay
        };
    }

    private async Task<bool> DeleteTrustedAndVerifyAsync(
        ProjectAssetTrustedBlob trusted,
        CancellationToken cancellationToken)
    {
        try
        {
            if (!BlobETagNormalizer.TryNormalize(
                    trusted.Receipt.ETag, out var normalizedTrustedETag))
                return false;

            await blobStore.DeleteIfMatchAsync(
                trusted.Location, normalizedTrustedETag, cancellationToken);
            if (!string.IsNullOrWhiteSpace(trusted.Receipt.VersionId))
            {
                await blobStore.DeleteVersionIfMatchAsync(
                    trusted.Location,
                    trusted.Receipt.VersionId,
                    normalizedTrustedETag,
                    cancellationToken);
                if (await blobStore.GetVerifiedVersionReceiptAsync(
                        trusted.Location,
                        trusted.Receipt.VersionId,
                        trusted.Manifest.MimeType,
                        trusted.Manifest.ContentLength,
                        trusted.Manifest.ContentHash,
                        cancellationToken) is not null)
                    return false;
            }
            return await blobStore.GetVerifiedReceiptAsync(
                trusted.Location,
                trusted.Manifest.MimeType,
                trusted.Manifest.ContentLength,
                trusted.Manifest.ContentHash,
                cancellationToken) is null;
        }
        catch (ProjectAssetStorageException)
        {
            return false;
        }
    }

    private static bool SameLocation(
        ProtectedProjectAssetBlobLocation left,
        ProtectedProjectAssetBlobLocation right) =>
        string.Equals(left.Container, right.Container, StringComparison.Ordinal) &&
        string.Equals(left.ObjectName, right.ObjectName, StringComparison.Ordinal);

    private static bool IsSanitizationRejectionCode(string code) => code is
        "image-format-rejected" or
        "image-decode-rejected" or
        "image-frame-count-rejected" or
        "image-dimensions-rejected" or
        "image-output-too-large";

    public async Task<ProjectAssetOperationResult> RejectInvalidUploadAsync(
        Guid userPublicId,
        Guid organizationPublicId,
        Guid projectPublicId,
        ProjectAssetFinalizeWork work,
        Guid leaseId,
        string sourceETag,
        ProjectAssetInspectionFailure failure,
        CancellationToken cancellationToken)
    {
        var code = failure switch
        {
            ProjectAssetInspectionFailure.TooLarge => "file-too-large",
            ProjectAssetInspectionFailure.LengthMismatch => "length-mismatch",
            ProjectAssetInspectionFailure.InvalidContentType => "mime-mismatch",
            ProjectAssetInspectionFailure.ImageTooLarge => "image-pixel-limit",
            _ => "invalid-file-content"
        };
        var rejected = await repository.RejectFinalizeAsync(
            userPublicId,
            organizationPublicId,
            projectPublicId,
            work.IntentPublicId,
            leaseId,
            code,
            cancellationToken);
        if (!rejected.Succeeded ||
            rejected.IntentStatus != ProjectAssetUploadIntentStatus.Rejected ||
            !string.Equals(rejected.Code, "rejected", StringComparison.Ordinal))
            return FromMutation(rejected);
        await DeleteBestEffortAsync(work.IncomingLocation!, sourceETag);
        return new ProjectAssetOperationResult(
            ProjectAssetOutcome.ValidationFailed,
            code,
            IntentPublicId: work.IntentPublicId,
            IntentStatus: rejected.IntentStatus ?? ProjectAssetUploadIntentStatus.Rejected,
            IntentRowVersion: rejected.IntentRowVersion,
            ProjectRowVersion: rejected.ProjectRowVersion,
            Errors: new FieldValidationErrors
            {
                { "file", code, InspectionMessage(failure) }
            });
    }

    private static string InspectionMessage(ProjectAssetInspectionFailure failure) => failure switch
    {
        ProjectAssetInspectionFailure.TooLarge => "El archivo supera el tamaño permitido.",
        ProjectAssetInspectionFailure.LengthMismatch => "El tamaño cargado no coincide con el declarado.",
        ProjectAssetInspectionFailure.InvalidContentType => "El tipo real del archivo no coincide.",
        ProjectAssetInspectionFailure.ImageTooLarge => "La imagen supera 25 millones de píxeles.",
        _ => "El contenido no corresponde a una imagen o PDF válido."
    };

    private async Task DeleteBestEffortAsync(
        ProtectedProjectAssetBlobLocation location,
        string? expectedETag)
    {
        try
        {
            await blobStore.DeleteIfMatchAsync(location, expectedETag, CancellationToken.None);
        }
        catch
        {
            // Lifecycle cleanup removes abandoned incoming blobs.
        }
    }
}
