using System.Text;
using FundingPlatform.Core.ProjectAssets;
using FundingPlatform.Core.Validation;

namespace FundingPlatform.Application.ProjectAssets;

internal static class ProjectAssetValidation
{
    public static FieldValidationErrors ValidateCreate(
        ProjectAssetPolicy policy,
        byte[] projectRowVersion,
        ProjectAssetKind kind,
        string? fileName,
        string? mimeType,
        long contentLength)
    {
        var errors = new FieldValidationErrors();
        if (projectRowVersion.Length != 8)
            errors.Set("projectETag", "api-validation-152", "El ETag del proyecto es obligatorio.");
        if (kind is not (ProjectAssetKind.Image or ProjectAssetKind.Document or ProjectAssetKind.Video))
            errors.Set("kind", "api-validation-153", "Sólo se admiten imágenes, PDF, texto UTF-8 y video MP4.");
        var normalizedName = fileName?.Trim().Normalize(NormalizationForm.FormKC);
        if (string.IsNullOrWhiteSpace(normalizedName) || normalizedName.Length > 260 ||
            normalizedName.Any(char.IsControl) || normalizedName.Contains('/') ||
            normalizedName.Contains('\\'))
            errors.Set("fileName", "api-validation-154", "Usa un nombre de archivo válido de hasta 260 caracteres.");
        if (!MimeMatchesName(kind, normalizedName, mimeType))
            errors.Set("mimeType", "api-validation-155", "La extensión y el tipo del archivo no coinciden o no están permitidos.");
        var maximum = MaximumFor(policy, kind, mimeType);
        if (contentLength < 1 || contentLength > maximum)
            errors.Set("contentLength", "api-validation-156", $"El archivo debe pesar entre 1 byte y {maximum} bytes.", max: maximum);
        return errors;
    }

    public static FieldValidationErrors ValidateMetadata(
        byte[] assetRowVersion,
        byte[] projectRowVersion,
        ProjectAssetMetadata metadata)
    {
        var errors = new FieldValidationErrors();
        if (assetRowVersion.Length != 8 || projectRowVersion.Length != 8)
            errors.Set("ifMatch", "api-validation-151", "Los ETag del adjunto y del proyecto son obligatorios.");
        if (metadata.DisplayName.Length is < 1 or > 200)
            errors.Set("displayName", "api-validation-157", "El nombre visible debe tener entre 1 y 200 caracteres.");
        if (metadata.AltText?.Length > 300)
            errors.Set("altText", "api-validation-158", "El texto alternativo admite hasta 300 caracteres.");
        if (metadata.Caption?.Length > 1000)
            errors.Set("caption", "api-validation-159", "La descripción admite hasta 1000 caracteres.");
        if (metadata.IsCover && string.IsNullOrWhiteSpace(metadata.AltText))
            errors.Set("altText", "api-validation-160", "La portada necesita texto alternativo.");
        return errors;
    }

    public static long MaximumFor(ProjectAssetPolicy policy, ProjectAssetKind kind, string? mimeType = null) => kind switch
    {
        ProjectAssetKind.Image => policy.MaxImageBytes,
        ProjectAssetKind.Document => mimeType == "text/plain" ? Math.Min(policy.MaxDocumentBytes, 1_048_576) : policy.MaxDocumentBytes,
        ProjectAssetKind.Video => policy.MaxDocumentBytes,
        _ => 0
    };

    private static bool MimeMatchesName(
        ProjectAssetKind kind,
        string? fileName,
        string? mimeType)
    {
        if (string.IsNullOrWhiteSpace(fileName) || string.IsNullOrWhiteSpace(mimeType)) return false;
        var extension = Path.GetExtension(fileName).ToLowerInvariant();
        return (kind, mimeType, extension) switch
        {
            (ProjectAssetKind.Image, "image/jpeg", ".jpg" or ".jpeg") => true,
            (ProjectAssetKind.Image, "image/png", ".png") => true,
            (ProjectAssetKind.Image, "image/webp", ".webp") => true,
            (ProjectAssetKind.Document, "application/pdf", ".pdf") => true,
            (ProjectAssetKind.Document, "text/plain", ".txt") => true,
            (ProjectAssetKind.Video, "video/mp4", ".mp4") => true,
            _ => false
        };
    }

    public static string CanonicalExtension(string mimeType) => mimeType switch
    {
        "image/jpeg" => ".jpg",
        "image/png" => ".png",
        "image/webp" => ".webp",
        "application/pdf" => ".pdf",
        "text/plain" => ".txt",
        "video/mp4" => ".mp4",
        _ => throw new ArgumentOutOfRangeException(nameof(mimeType))
    };

    public static string? NormalizeOptional(string? value) =>
        string.IsNullOrWhiteSpace(value) ? null : value.Trim().Normalize(NormalizationForm.FormKC);
}
