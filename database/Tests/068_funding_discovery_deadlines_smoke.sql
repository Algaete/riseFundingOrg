/* Synthetic data only; all fixture and translation changes are rolled back. */
SET NOCOUNT ON;
SET XACT_ABORT ON;
DECLARE @InitialTransactionCount INT = @@TRANCOUNT;
IF @InitialTransactionCount = 0 BEGIN TRANSACTION;
ELSE SAVE TRANSACTION FP_Smoke068;
BEGIN TRY
 DECLARE @Actor UNIQUEIDENTIFIER = NEWID(), @Opportunity UNIQUEIDENTIFIER = NEWID(), @Now DATETIME2(7) = SYSUTCDATETIME();
 DECLARE @Tag NVARCHAR(80) = N'deadline-smoke-' + CONVERT(NVARCHAR(36), @Actor);
 INSERT dbo.FundingPlatform_Users(PublicId,Email,NormalizedEmail,DisplayName,PasswordHash,SecurityStamp,EmailConfirmed,Status,PreferredLocale,TwoFactorEnabled)
 VALUES(@Actor,@Tag + N'@example.invalid',UPPER(@Tag + N'@example.invalid'),@Tag,N'not-a-credential',@Tag,1,2,N'es-CL',1);
 DECLARE @UserId BIGINT = SCOPE_IDENTITY();
 INSERT dbo.FundingPlatform_UserRoles(UserId,RoleId) SELECT @UserId,Id FROM dbo.FundingPlatform_Roles WHERE NormalizedName = N'ADMIN';
 INSERT dbo.FundingPlatform_Funders(PublicId,Slug,Name,NormalizedName,WebsiteUrl,PublicationStatus,PublishedAtUtc,ReviewedAtUtc,ContentVersion,IsActive,CreatedAtUtc,UpdatedAtUtc)
 VALUES(NEWID(),@Tag,@Tag,UPPER(@Tag),N'https://example.invalid/funder',2,@Now,@Now,1,1,@Now,@Now);
 DECLARE @FunderId BIGINT = SCOPE_IDENTITY();
 INSERT dbo.FundingPlatform_FundingOpportunities(PublicId,Slug,Title,Description,Summary,SponsorName,
    AmountStatus,DeadlineType,DeadlinePrecision,GeographicScope,RemoteApplication,PublicationStatus,PublishedAtUtc,LastVerifiedAtUtc,DataQualityScore,ContentVersion,IsActive,ReviewedAtUtc)
 VALUES(@Opportunity,@Tag,@Tag,N'Description',N'Summary',@Tag,2,2,0,2,0,2,@Now,@Now,100,1,1,@Now);
 DECLARE @Id BIGINT = SCOPE_IDENTITY();
 INSERT dbo.FundingPlatform_FundingOpportunityCategories(FundingOpportunityId,FundingCategoryId) VALUES(@Id,1);
 INSERT dbo.FundingPlatform_FundingOpportunityFunders(FundingOpportunityId,FunderId,Role,IsActive,CreatedAtUtc,UpdatedAtUtc) VALUES(@Id,@FunderId,1,1,@Now,@Now);
 DECLARE @SourceId INT = (SELECT TOP(1) Id FROM dbo.FundingPlatform_FundingSources WHERE IsEnabled = 1 ORDER BY Id);
 DECLARE @Hash BINARY(32) = HASHBYTES('SHA2_256',@Tag);
 INSERT dbo.FundingPlatform_FundingOpportunitySourceLinks(FundingOpportunityId,FundingSourceId,SourceItemKeyHash,SourceUrl,CanonicalUrlHash,FirstSeenAtUtc,LastSeenAtUtc,IsPrimary,IsActive)
 VALUES(@Id,@SourceId,@Hash,N'https://example.invalid/terms',@Hash,@Now,@Now,1,1);
 INSERT dbo.FundingPlatform_FundingFieldEvidence(FundingOpportunityId,FieldPath,ValueJson,ExtractionMethod,IsSelected,IsManualLock,CreatedAtUtc)
 SELECT @Id,path,N'{"status":"unknown","value":null}',1,1,0,@Now
 FROM (VALUES(N'/title'),(N'/description'),(N'/eligibilityDescription'),(N'/closeDate')) fields(path);
 IF NOT EXISTS(SELECT 1 FROM dbo.FundingPlatform_ifn_FundingOpportunityPublicReady() WHERE FundingOpportunityId = @Id)
    THROW 56040,N'Synthetic opportunity must be public-ready.',1;
 DECLARE @Filters NVARCHAR(MAX) = (SELECT @Tag AS query, 1 AS page, 10 AS pageSize, CAST(1 AS BIT) AS onlyOpen FOR JSON PATH, WITHOUT_ARRAY_WRAPPER);
 DECLARE @Result TABLE(Json NVARCHAR(MAX));
 INSERT @Result EXEC dbo.FundingPlatform_usp_FundingDiscovery_Search @Filters;
 IF COALESCE((SELECT JSON_VALUE(Json,'$.items[0].deadlineType') FROM @Result),N'') <> N'2'
    OR COALESCE((SELECT JSON_VALUE(Json,'$.items[0].deadlinePrecision') FROM @Result),N'') <> N'0'
    OR (SELECT JSON_VALUE(Json,'$.items[0].closeAtUtc') FROM @Result) IS NOT NULL
    THROW 56801,N'Continuous intake must retain its explicit type and no invented date.',1;
 DECLARE @Closing DATETIME2(3) = DATEADD(DAY,7,@Now);
 UPDATE dbo.FundingPlatform_FundingOpportunities SET DeadlineType=1,DeadlinePrecision=2,
   CloseAtUtc=@Closing,CloseDate=CONVERT(DATE,@Closing),DeadlineTimeZoneId=N'Europe/London' WHERE Id=@Id;
 DELETE @Result;
 INSERT @Result EXEC dbo.FundingPlatform_usp_FundingDiscovery_Search @Filters,1;
 IF COALESCE((SELECT JSON_VALUE(Json,'$.items[0].deadlineType') FROM @Result),N'') <> N'1'
    OR COALESCE((SELECT JSON_VALUE(Json,'$.items[0].deadlinePrecision') FROM @Result),N'') <> N'2'
    OR COALESCE((SELECT JSON_VALUE(Json,'$.items[0].deadlineTimeZoneId') FROM @Result),N'') <> N'Europe/London'
    OR COALESCE((SELECT TRY_CONVERT(DATETIMEOFFSET(3),JSON_VALUE(Json,'$.items[0].closeAtUtc')) FROM @Result),'1900-01-01') <> TODATETIMEOFFSET(@Closing,'+00:00')
    THROW 56802,N'Exact deadline, UTC offset and zone must survive translated discovery.',1;
 UPDATE dbo.FundingPlatform_FundingOpportunities SET CloseAtUtc=DATEADD(DAY,-1,@Now),CloseDate=CONVERT(DATE,DATEADD(DAY,-1,@Now)) WHERE Id=@Id;
 DELETE @Result;
 INSERT @Result EXEC dbo.FundingPlatform_usp_FundingDiscovery_Search @Filters;
 IF COALESCE((SELECT JSON_VALUE(Json,'$.totalCount') FROM @Result),N'') <> N'0'
    THROW 56803,N'Expired exact deadlines must stay out of the open filter.',1;
 SET @Filters=JSON_MODIFY(@Filters,'$.onlyOpen',CAST(0 AS BIT));
 DELETE @Result;
 INSERT @Result EXEC dbo.FundingPlatform_usp_FundingDiscovery_Search @Filters;
 IF COALESCE((SELECT JSON_VALUE(Json,'$.totalCount') FROM @Result),N'') <> N'1'
    THROW 56804,N'Historical search must preserve expired opportunities.',1;
 UPDATE dbo.FundingPlatform_FundingOpportunities SET DeadlineType=0,DeadlinePrecision=0,CloseAtUtc=NULL,CloseDate=NULL,DeadlineTimeZoneId=NULL WHERE Id=@Id;
 DELETE @Result;
 INSERT @Result EXEC dbo.FundingPlatform_usp_FundingDiscovery_Search @Filters;
 IF COALESCE((SELECT JSON_VALUE(Json,'$.items[0].deadlineType') FROM @Result),N'') <> N'0'
    OR (SELECT JSON_VALUE(Json,'$.items[0].closeAtUtc') FROM @Result) IS NOT NULL
    THROW 56805,N'Unknown deadline must stay distinct from continuous intake.',1;
 IF @InitialTransactionCount = 0 ROLLBACK TRANSACTION;
 ELSE ROLLBACK TRANSACTION FP_Smoke068;
END TRY
BEGIN CATCH
 IF @InitialTransactionCount = 0 AND @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
 ELSE IF XACT_STATE() = 1 ROLLBACK TRANSACTION FP_Smoke068;
 THROW;
END CATCH;
