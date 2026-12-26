using System.Globalization;
using System.Security.Cryptography;
using System.Text;
using FundingPlatform.Core.ProjectAssets;
using FundingPlatform.Core.Validation;
using static FundingPlatform.Application.ProjectAssets.ProjectAssetResults;
using static FundingPlatform.Application.ProjectAssets.ProjectAssetValidation;

namespace FundingPlatform.Application.ProjectAssets;

public sealed class ProjectAssetService(
    IProjectAssetRepository repository,
    IProjectAssetBlobStore blobStore,
    IProjectAssetContentInspector inspector,
    IProjectAssetScanner scanner,
    IProjectAssetTrustedContentPromoter promoter,
    IProjectAssetCompletionTokenService completionTokenService,
    ProjectAssetPolicy policy,
    TimeProvider timeProvider)
{
    private readonly ProjectAssetScanService _scan = new(repository, blobStore, inspector, scanner, promoter, policy);

    public async Task<ProjectAssetCreateResult> CreateUploadIntentAsync(
        Guid userPublicId,
        Guid organizationPublicId,
        Guid projectPublicId,
        byte[] expectedProjectRowVersion,
        ProjectAssetKind kind,
        string? fileName,
        string? mimeType,
        long contentLength,
        CancellationToken cancellationToken)
    {
        if (!policy.Enabled) return ProjectAssetCreateResult.Disabled();
        var normalizedMimeType = mimeType?.Trim().ToLowerInvariant();
        var errors = ValidateCreate(
            policy, expectedProjectRowVersion, kind, fileName, normalizedMimeType, contentLength);
        if (errors.Count > 0)
            return ProjectAssetCreateResult.Invalid(MaximumFor(policy, kind, normalizedMimeType), errors);

        var normalizedName = fileName!.Trim().Normalize(NormalizationForm.FormKC);
        var maximum = MaximumFor(policy, kind, normalizedMimeType);
        var now = timeProvider.GetUtcNow();
        var expiresAt = now.Add(policy.UploadTimeToLive);
        var extension = CanonicalExtension(normalizedMimeType!);
        var randomLeaf = Convert.ToHexString(RandomNumberGenerator.GetBytes(16))
            .ToLowerInvariant();
        var objectName = string.Create(
            CultureInfo.InvariantCulture,
            $"{Guid.NewGuid():D}/{randomLeaf}{extension}");
        var incoming = new ProtectedProjectAssetBlobLocation(policy.IncomingContainer, objectName);
        var quarantine = new ProtectedProjectAssetBlobLocation(policy.QuarantineContainer, objectName);
        var trusted = new ProtectedProjectAssetBlobLocation(policy.TrustedContainer, objectName);
        var secret = completionTokenService.Create();

        ProjectAssetMutation mutation;
        try
        {
            mutation = await repository.CreateUploadIntentAsync(
                userPublicId,
                organizationPublicId,
                projectPublicId,
                expectedProjectRowVersion,
                kind,
                normalizedName,
                normalizedMimeType!,
                contentLength,
                maximum,
                incoming,
                quarantine,
                trusted,
                secret.Hash,
                expiresAt,
                cancellationToken);
        }
        catch (ProjectAssetDataException exception)
        {
            return CreateDataFailure(exception, maximum);
        }

        if (!mutation.Succeeded || mutation.IntentPublicId is null ||
            mutation.IntentStatus is null || mutation.ExpiresAtUtc is null ||
            mutation.IntentRowVersion is not { Length: 8 } ||
            mutation.ProjectRowVersion is not { Length: 8 })
            return ProjectAssetCreateResult.FromMutation(mutation, maximum);

        try
        {
            var grant = await blobStore.CreateUploadGrantAsync(
                incoming, normalizedMimeType!, mutation.ExpiresAtUtc.Value, cancellationToken);
            return new ProjectAssetCreateResult(
                ProjectAssetOutcome.Success,
                "created",
                mutation.IntentPublicId,
                kind,
                mutation.IntentStatus,
                mutation.ExpiresAtUtc,
                maximum,
                grant.UploadUri,
                grant.RequiredHeaders,
                secret.Token,
                mutation.IntentRowVersion,
                mutation.ProjectRowVersion);
        }
        catch (ProjectAssetStorageException)
        {
            // A completion token is never stored or reissued. The orphan intent expires.
            return new ProjectAssetCreateResult(
                ProjectAssetOutcome.Unavailable,
                "upload-grant-unavailable",
                MaxContentLength: maximum);
        }
    }

    public async Task<ProjectAssetOperationResult> CompleteUploadIntentAsync(
        Guid userPublicId,
        Guid organizationPublicId,
        Guid projectPublicId,
        Guid intentPublicId,
        string? completionToken,
        CancellationToken cancellationToken)
    {
        if (!policy.Enabled) return DisabledOperation(intentPublicId: intentPublicId);
        if (!completionTokenService.TryHash(completionToken ?? string.Empty, out var tokenHash))
            return new ProjectAssetOperationResult(
                ProjectAssetOutcome.NotFound, "invalid-token", IntentPublicId: intentPublicId);

        var leaseId = Guid.NewGuid();
        ProjectAssetFinalizeWork work;
        try
        {
            work = await repository.AcquireFinalizeAsync(
                userPublicId,
                organizationPublicId,
                projectPublicId,
                intentPublicId,
                tokenHash,
                leaseId,
                timeProvider.GetUtcNow().Add(policy.FinalizeLease),
                cancellationToken);
        }
        catch (ProjectAssetDataException exception)
        {
            return OperationDataFailure(exception, intentPublicId);
        }

        if (!work.Succeeded)
            return FromWork(MapCode(work.Code), work);
        if (work.Code == "finalizing")
            return FromWork(ProjectAssetOutcome.Processing, work);
        if (work.IntentStatus == ProjectAssetUploadIntentStatus.Completed)
        {
            try
            {
                return await _scan.ResumeCompletedAsync(
                    userPublicId, organizationPublicId, projectPublicId, work, cancellationToken);
            }
            catch (ProjectAssetStorageException exception)
            {
                return StorageFailure(exception, intentPublicId);
            }
            catch (ProjectAssetDataException exception)
            {
                return OperationDataFailure(exception, intentPublicId);
            }
        }

        if (work.Code != "acquired" || work.FinalizeLeaseId != leaseId ||
            work.IncomingLocation is null || work.QuarantineLocation is null ||
            work.TrustedLocation is null || work.ExpectedContentLength is null ||
            work.MaxContentLength is null || work.ProjectRowVersion is not { Length: 8 })
            return FromWork(ProjectAssetOutcome.Conflict, work, "invalid-finalize-work");

        try
        {
            await using var source = await blobStore.OpenReadAsync(
                work.IncomingLocation, null, cancellationToken);
            var inspection = await inspector.InspectAsync(
                work.Kind,
                source,
                work.ExpectedContentLength.Value,
                Math.Min(work.MaxContentLength.Value, MaximumFor(policy, work.Kind)),
                policy.MaxImagePixels,
                cancellationToken);
            if (!inspection.IsValid || inspection.ContentHash is null ||
                string.IsNullOrWhiteSpace(inspection.VerifiedMimeType))
                return await _scan.RejectInvalidUploadAsync(
                    userPublicId,
                    organizationPublicId,
                    projectPublicId,
                    work,
                    leaseId,
                    source.ETag,
                    inspection.Failure,
                    cancellationToken);

            var completed = await repository.CompleteUploadIntentAsync(
                userPublicId,
                organizationPublicId,
                projectPublicId,
                intentPublicId,
                leaseId,
                work.ProjectRowVersion,
                inspection.VerifiedMimeType,
                inspection.ActualLength,
                inspection.ContentHash,
                inspection.PixelWidth,
                inspection.PixelHeight,
                policy.ScanProvider,
                cancellationToken);
            if (!completed.Succeeded || completed.AssetPublicId is null ||
                completed.AssetRowVersion is not { Length: 8 })
            {
                await ReleaseBestEffortAsync(
                    userPublicId, organizationPublicId, projectPublicId,
                    intentPublicId, leaseId, completed.Code);
                return FromMutation(completed);
            }

            return await _scan.QuarantineAndScanAsync(
                userPublicId,
                organizationPublicId,
                projectPublicId,
                work.Kind,
                work.IncomingLocation,
                source.ETag,
                work.QuarantineLocation,
                work.TrustedLocation,
                completed.AssetPublicId.Value,
                completed.AssetRowVersion,
                inspection.VerifiedMimeType,
                inspection.ActualLength,
                inspection.ContentHash,
                completed.ProjectRowVersion,
                cancellationToken);
        }
        catch (ProjectAssetStorageException exception)
        {
            await ReleaseBestEffortAsync(
                userPublicId, organizationPublicId, projectPublicId,
                intentPublicId, leaseId, exception.Code);
            return StorageFailure(exception, intentPublicId);
        }
        catch (ProjectAssetDataException exception)
        {
            return OperationDataFailure(exception, intentPublicId);
        }
    }

    public async Task<ProjectAssetReadResult<ProjectAssetCollection>> ListAsync(
        Guid userPublicId,
        Guid organizationPublicId,
        Guid projectPublicId,
        CancellationToken cancellationToken)
    {
        if (!policy.Enabled) return ProjectAssetReadResult<ProjectAssetCollection>.Disabled();
        try
        {
            var collection = await repository.ListAsync(
                userPublicId, organizationPublicId, projectPublicId, cancellationToken);
            return new ProjectAssetReadResult<ProjectAssetCollection>(
                ProjectAssetOutcome.Success, "ok", collection);
        }
        catch (ProjectAssetDataException exception)
        {
            return ReadDataFailure<ProjectAssetCollection>(exception);
        }
    }

    public async Task<ProjectAssetReadResult<ProjectAssetUploadIntent>> GetUploadIntentAsync(
        Guid userPublicId,
        Guid organizationPublicId,
        Guid projectPublicId,
        Guid intentPublicId,
        CancellationToken cancellationToken)
    {
        if (!policy.Enabled) return ProjectAssetReadResult<ProjectAssetUploadIntent>.Disabled();
        try
        {
            var value = await repository.GetUploadIntentAsync(
                userPublicId, organizationPublicId, projectPublicId,
                intentPublicId, cancellationToken);
            return value is null
                ? new ProjectAssetReadResult<ProjectAssetUploadIntent>(
                    ProjectAssetOutcome.NotFound, "upload-intent-not-found")
                : new ProjectAssetReadResult<ProjectAssetUploadIntent>(
                    ProjectAssetOutcome.Success, "ok", value);
        }
        catch (ProjectAssetDataException exception)
        {
            return ReadDataFailure<ProjectAssetUploadIntent>(exception);
        }
    }

    public async Task<ProjectAssetOperationResult> UpdateMetadataAsync(
        Guid userPublicId,
        Guid organizationPublicId,
        Guid projectPublicId,
        Guid assetPublicId,
        byte[] expectedAssetRowVersion,
        byte[] expectedProjectRowVersion,
        ProjectAssetMetadata metadata,
        CancellationToken cancellationToken)
    {
        if (!policy.Enabled) return DisabledOperation(assetPublicId: assetPublicId);
        var normalized = metadata with
        {
            DisplayName = metadata.DisplayName?.Trim().Normalize(NormalizationForm.FormKC) ?? string.Empty,
            AltText = NormalizeOptional(metadata.AltText),
            Caption = NormalizeOptional(metadata.Caption)
        };
        var errors = ValidateMetadata(expectedAssetRowVersion, expectedProjectRowVersion, normalized);
        if (errors.Count > 0)
            return new ProjectAssetOperationResult(
                ProjectAssetOutcome.ValidationFailed, "invalid-metadata",
                AssetPublicId: assetPublicId, Errors: errors);
        try
        {
            return FromMutation(await repository.UpdateMetadataAsync(
                userPublicId,
                organizationPublicId,
                projectPublicId,
                assetPublicId,
                expectedAssetRowVersion,
                expectedProjectRowVersion,
                normalized,
                cancellationToken));
        }
        catch (ProjectAssetDataException exception)
        {
            return OperationDataFailure(exception, assetPublicId: assetPublicId);
        }
    }

    public async Task<ProjectAssetOperationResult> ReorderAsync(
        Guid userPublicId,
        Guid organizationPublicId,
        Guid projectPublicId,
        byte[] expectedProjectRowVersion,
        IReadOnlyList<(Guid AssetPublicId, byte[] RowVersion)> items,
        CancellationToken cancellationToken)
    {
        if (!policy.Enabled) return DisabledOperation();
        var errors = new FieldValidationErrors();
        if (expectedProjectRowVersion.Length != 8)
            errors.Set("projectETag", "api-validation-149", "El ETag del proyecto no es válido.");
        if (items.Count > 12 || items.Select(item => item.AssetPublicId).Distinct().Count() != items.Count ||
            items.Any(item => item.AssetPublicId == Guid.Empty || item.RowVersion.Length != 8))
            errors.Set("items", "api-validation-150", "El orden debe contener hasta 12 adjuntos distintos con ETag válido.");
        if (errors.Count > 0)
            return new ProjectAssetOperationResult(
                ProjectAssetOutcome.ValidationFailed, "invalid-order", Errors: errors);
        var order = items.Select((item, index) => new ProjectAssetOrderItem(
            item.AssetPublicId, item.RowVersion, checked((short)index))).ToArray();
        try
        {
            return FromMutation(await repository.ReorderAsync(
                userPublicId,
                organizationPublicId,
                projectPublicId,
                expectedProjectRowVersion,
                order,
                cancellationToken));
        }
        catch (ProjectAssetDataException exception)
        {
            return OperationDataFailure(exception);
        }
    }

    public async Task<ProjectAssetOperationResult> DeleteAsync(
        Guid userPublicId,
        Guid organizationPublicId,
        Guid projectPublicId,
        Guid assetPublicId,
        byte[] expectedAssetRowVersion,
        byte[] expectedProjectRowVersion,
        CancellationToken cancellationToken)
    {
        if (!policy.Enabled) return DisabledOperation(assetPublicId: assetPublicId);
        if (expectedAssetRowVersion.Length != 8 || expectedProjectRowVersion.Length != 8)
            return new ProjectAssetOperationResult(
                ProjectAssetOutcome.ValidationFailed,
                "invalid-etag",
                AssetPublicId: assetPublicId,
                Errors: new FieldValidationErrors
                {
                    { "ifMatch", "api-validation-151", "Los ETag del adjunto y del proyecto son obligatorios." }
                });
        try
        {
            // SQL hides the record first. Physical blob retention cleanup is a separate worker concern.
            return FromMutation(await repository.DeleteAsync(
                userPublicId,
                organizationPublicId,
                projectPublicId,
                assetPublicId,
                expectedAssetRowVersion,
                expectedProjectRowVersion,
                cancellationToken));
        }
        catch (ProjectAssetDataException exception)
        {
            return OperationDataFailure(exception, assetPublicId: assetPublicId);
        }
    }

    public async Task<ProjectAssetContentResult> GetTrustedContentAsync(
        Guid userPublicId,
        Guid organizationPublicId,
        Guid projectPublicId,
        Guid assetPublicId,
        CancellationToken cancellationToken)
    {
        if (!policy.Enabled)
            return new ProjectAssetContentResult(ProjectAssetOutcome.Disabled, "project-assets-disabled");
        try
        {
            var claim = await repository.GetTrustedContentAsync(
                userPublicId, organizationPublicId, projectPublicId,
                assetPublicId, cancellationToken);
            if (claim is null)
                return new ProjectAssetContentResult(ProjectAssetOutcome.NotFound, "asset-content-not-found");
            var content = await blobStore.OpenReadAsync(
                claim.Location, claim.BlobETag, cancellationToken);
            if (content.ContentLength != claim.ContentLength ||
                !string.Equals(content.ContentType, claim.MimeType, StringComparison.OrdinalIgnoreCase))
            {
                await content.DisposeAsync();
                return new ProjectAssetContentResult(
                    ProjectAssetOutcome.Conflict, "trusted-content-conflict");
            }
            return new ProjectAssetContentResult(
                ProjectAssetOutcome.Success, "ok", claim, content);
        }
        catch (ProjectAssetStorageException)
        {
            return new ProjectAssetContentResult(
                ProjectAssetOutcome.Unavailable, "trusted-content-unavailable");
        }
        catch (ProjectAssetDataException exception)
        {
            var failure = ReadDataFailure<ProjectAssetTrustedContent>(exception);
            return new ProjectAssetContentResult(failure.Outcome, failure.Code);
        }
    }

    private async Task ReleaseBestEffortAsync(
        Guid userPublicId,
        Guid organizationPublicId,
        Guid projectPublicId,
        Guid intentPublicId,
        Guid leaseId,
        string errorCode)
    {
        try
        {
            await repository.ReleaseFinalizeAsync(
                userPublicId,
                organizationPublicId,
                projectPublicId,
                intentPublicId,
                leaseId,
                errorCode,
                CancellationToken.None);
        }
        catch
        {
            // Original storage failure is the useful result; an expired lease enables retry.
        }
    }
}
