-- Expose reviewed deadline metadata without changing filters, publication, translation or paging.
CREATE OR ALTER PROCEDURE dbo.FundingPlatform_usp_FundingDiscovery_Search @FiltersJson NVARCHAR(MAX), @IncludeReviewedTranslations BIT = 0
AS
BEGIN
 SET NOCOUNT ON;
 IF ISJSON(@FiltersJson) <> 1 THROW 55704, N'Invalid filters.', 1;
 DECLARE @Query NVARCHAR(300), @Country SMALLINT, @Region INT, @Category INT, @FundingType SMALLINT, @OrganizationType SMALLINT, @Language SMALLINT,
   @Kind TINYINT, @Consortium BIT, @International BIT, @Minimum DECIMAL(19,4), @Maximum DECIMAL(19,4), @Currency CHAR(3),
   @ClosingFrom DATE, @ClosingTo DATE, @OnlyOpen BIT, @Page INT, @PageSize INT;
 SELECT @Query = query, @Country = countryId, @Region = regionId, @Category = categoryId, @FundingType = fundingTypeId,
   @OrganizationType = organizationTypeId, @Language = languageId, @Kind = funderKind, @Consortium = requiresConsortium,
   @International = requiresInternationalPartner, @Minimum = minimumAmount, @Maximum = maximumAmount, @Currency = currency,
   @ClosingFrom = closingFrom, @ClosingTo = closingTo, @OnlyOpen = onlyOpen, @Page = page, @PageSize = pageSize
 FROM OPENJSON(@FiltersJson) WITH(query NVARCHAR(300), countryId SMALLINT, regionId INT, categoryId INT, fundingTypeId SMALLINT,
   organizationTypeId SMALLINT, languageId SMALLINT, funderKind TINYINT, requiresConsortium BIT, requiresInternationalPartner BIT,
   minimumAmount DECIMAL(19,4), maximumAmount DECIMAL(19,4), currency CHAR(3), closingFrom DATE, closingTo DATE, onlyOpen BIT, page INT, pageSize INT);
 IF @Page IS NULL OR @Page NOT BETWEEN 1 AND 10000 OR @PageSize IS NULL OR @PageSize NOT BETWEEN 1 AND 50
    OR @Minimum < 0 OR @Maximum < 0 OR @Minimum > @Maximum OR ((@Minimum IS NOT NULL OR @Maximum IS NOT NULL) AND @Currency IS NULL)
    THROW 55704, N'Invalid filters.', 1;
 DECLARE @Like NVARCHAR(610) = CASE WHEN NULLIF(LTRIM(RTRIM(@Query)), N'') IS NULL THEN NULL ELSE N'%' +
   REPLACE(REPLACE(REPLACE(REPLACE(@Query, N'~', N'~~'), N'%', N'~%'), N'_', N'~_'), N'[', N'~[') + N'%' END;
 DECLARE @TranslationMatches TABLE(FundingOpportunityId BIGINT PRIMARY KEY);
 IF @IncludeReviewedTranslations = 1 AND NULLIF(LTRIM(RTRIM(@Query)), N'') IS NOT NULL
    INSERT @TranslationMatches SELECT FundingOpportunityId
    FROM dbo.FundingPlatform_ifn_FundingTranslationSearch(@Query);
 SELECT p.Id INTO #Ids
 FROM dbo.FundingPlatform_FundingOpportunities p
 INNER JOIN dbo.FundingPlatform_ifn_FundingOpportunityPublicReady() ready ON ready.FundingOpportunityId = p.Id
 LEFT JOIN dbo.FundingPlatform_FundingDiscovery metadata ON metadata.FundingOpportunityId = p.Id AND metadata.ContentVersion = p.ContentVersion
 WHERE (@Like IS NULL OR p.Title LIKE @Like ESCAPE N'~' OR p.Summary LIKE @Like ESCAPE N'~' OR p.SponsorName LIKE @Like ESCAPE N'~'
   OR EXISTS(SELECT 1 FROM @TranslationMatches t WHERE t.FundingOpportunityId = p.Id))
   AND (@Country IS NULL OR p.GeographicScope = 2 OR EXISTS(SELECT 1 FROM dbo.FundingPlatform_FundingOpportunityCountries WHERE FundingOpportunityId = p.Id AND CountryId = @Country))
   AND (@Region IS NULL OR p.GeographicScope = 2 OR EXISTS(SELECT 1 FROM dbo.FundingPlatform_FundingOpportunityRegions WHERE FundingOpportunityId = p.Id AND RegionId = @Region))
   AND (@Category IS NULL OR EXISTS(SELECT 1 FROM dbo.FundingPlatform_FundingOpportunityCategories WHERE FundingOpportunityId = p.Id AND FundingCategoryId = @Category))
   AND (@FundingType IS NULL OR p.FundingTypeId = @FundingType)
   AND (@OrganizationType IS NULL OR (EXISTS(SELECT 1 FROM dbo.FundingPlatform_FundingOpportunityOrganizationTypes WHERE FundingOpportunityId = p.Id AND OrganizationTypeId = @OrganizationType AND EligibilityMode = 1)
     AND NOT EXISTS(SELECT 1 FROM dbo.FundingPlatform_FundingOpportunityOrganizationTypes WHERE FundingOpportunityId = p.Id AND OrganizationTypeId = @OrganizationType AND EligibilityMode = 2)))
   AND (@Language IS NULL OR EXISTS(SELECT 1 FROM dbo.FundingPlatform_FundingOpportunityLanguages WHERE FundingOpportunityId = p.Id AND LanguageId = @Language))
   AND (@Kind IS NULL OR TRY_CONVERT(TINYINT, JSON_VALUE(metadata.DataJson, '$.funderKind')) = @Kind)
   AND (@Consortium IS NULL OR JSON_VALUE(metadata.DataJson, '$.requiresConsortium') = CASE WHEN @Consortium = 1 THEN N'true' ELSE N'false' END)
   AND (@International IS NULL OR JSON_VALUE(metadata.DataJson, '$.requiresInternationalPartner') = CASE WHEN @International = 1 THEN N'true' ELSE N'false' END)
   AND (@Currency IS NULL OR p.Currency = @Currency)
   AND (@Minimum IS NULL OR (p.AmountStatus = 1 AND (p.MaxAmount >= @Minimum OR (p.MaxAmount IS NULL AND p.MinAmount IS NOT NULL))))
   AND (@Maximum IS NULL OR (p.AmountStatus = 1 AND (p.MinAmount <= @Maximum OR (p.MinAmount IS NULL AND p.MaxAmount IS NOT NULL))))
   AND (@ClosingFrom IS NULL OR p.CloseDate >= @ClosingFrom) AND (@ClosingTo IS NULL OR p.CloseDate <= @ClosingTo)
   AND (@OnlyOpen = 0 OR ((p.OpenDate IS NULL OR p.OpenDate <= CONVERT(DATE, SYSUTCDATETIME())) AND
     (p.DeadlineType = 2 OR (p.DeadlineType = 1 AND ((p.DeadlinePrecision = 2 AND p.CloseAtUtc > SYSUTCDATETIME())
       OR (p.DeadlinePrecision = 1 AND p.CloseDate >= CONVERT(DATE, SYSUTCDATETIME())))))));
 SELECT (SELECT (SELECT COUNT_BIG(1) FROM #Ids) AS totalCount, @Page AS page, @PageSize AS pageSize,
   JSON_QUERY((SELECT p.PublicId AS id, p.ContentVersion AS contentVersion, p.Slug AS slug, p.Title AS title, p.Summary AS summary,
     source.SourceName AS sourceName, source.SourceUrl AS sourceUrl, TODATETIMEOFFSET(p.LastVerifiedAtUtc, '+00:00') AS lastVerifiedAtUtc,
     p.MinAmount AS minimumAmount, p.MaxAmount AS maximumAmount, p.Currency AS currency, p.CloseDate AS closeDate,
     p.DeadlineType AS deadlineType, p.DeadlinePrecision AS deadlinePrecision,
     TODATETIMEOFFSET(p.CloseAtUtc, '+00:00') AS closeAtUtc, p.DeadlineTimeZoneId AS deadlineTimeZoneId,
     JSON_QUERY(metadata.DataJson) AS classification
     FROM #Ids ids INNER JOIN dbo.FundingPlatform_FundingOpportunities p ON p.Id = ids.Id
     LEFT JOIN dbo.FundingPlatform_FundingDiscovery metadata ON metadata.FundingOpportunityId = p.Id AND metadata.ContentVersion = p.ContentVersion
     CROSS APPLY(SELECT TOP(1) s.Name AS SourceName, l.SourceUrl FROM dbo.FundingPlatform_FundingOpportunitySourceLinks l
       INNER JOIN dbo.FundingPlatform_FundingSources s ON s.Id = l.FundingSourceId AND s.IsEnabled = 1
       WHERE l.FundingOpportunityId = p.Id AND l.IsActive = 1 AND l.IsPrimary = 1 ORDER BY l.FundingSourceId) source
     ORDER BY p.UpdatedAtUtc DESC, p.Id OFFSET (@Page - 1) * @PageSize ROWS FETCH NEXT @PageSize ROWS ONLY
     FOR JSON PATH, INCLUDE_NULL_VALUES)) AS items FOR JSON PATH, WITHOUT_ARRAY_WRAPPER) AS Json;
END;
GO
