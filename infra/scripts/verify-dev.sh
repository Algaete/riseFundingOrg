#!/usr/bin/env bash
set -euo pipefail

stage="${1:-base}"
case "$stage" in
  base|api|frontend) ;;
  *) echo "stage must be base, api or frontend" >&2; exit 2 ;;
esac

# Foundation rollout and a code-only release have different reviewed boundaries.
# The latter preserves the observed import-only dev environment; it does not
# certify Blob uploads, project assets or Defender as activated.
verification_profile="${AZURE_DEV_VERIFICATION_PROFILE:-foundation}"
case "$verification_profile" in
  foundation) ;;
  imports-only|on-demand-imports) [[ "$stage" != 'base' ]] || { echo 'Base requires the foundation profile.' >&2; exit 2; } ;;
  *) echo 'Unknown dev verification profile.' >&2; exit 2 ;;
esac

expected_frontend_release_sha="${EXPECTED_FRONTEND_RELEASE_SHA:-}"
if [[ "$stage" == "frontend" && ! "$expected_frontend_release_sha" =~ ^[0-9a-f]{40}$ ]]; then
  echo "EXPECTED_FRONTEND_RELEASE_SHA must be the exact 40-character commit deployed to the frontend" >&2
  exit 2
fi

if [[ ! "${AZURE_UNIQUE_SUFFIX:-}" =~ ^[a-z0-9]{8}$ ]]; then
  echo "AZURE_UNIQUE_SUFFIX must be exactly 8 lowercase letters or digits" >&2
  exit 2
fi
if [[ ! "${AZURE_SUBSCRIPTION_ID:-}" =~ ^[0-9a-fA-F-]{36}$ ]] ||
   [[ ! "${AZURE_TENANT_ID:-}" =~ ^[0-9a-fA-F-]{36}$ ]]; then
  echo "AZURE_SUBSCRIPTION_ID and AZURE_TENANT_ID must be explicit UUIDs" >&2
  exit 2
fi
if [[ ! "${AZURE_SQL_LOCATION:-}" =~ ^[a-z0-9]+$ ]]; then
  echo "AZURE_SQL_LOCATION must be an explicit Azure region code" >&2
  exit 2
fi

expected_min_replicas="${AZURE_API_MIN_REPLICAS:-0}"
if [[ "$expected_min_replicas" != "0" && "$expected_min_replicas" != "1" ]]; then
  echo "AZURE_API_MIN_REPLICAS must be 0 or 1" >&2
  exit 2
fi

resource_group="rg-rf-dev-${AZURE_UNIQUE_SUFFIX}"
api_name="ca-rf-dev-${AZURE_UNIQUE_SUFFIX}-api"
api_identity_name="id-rf-dev-${AZURE_UNIQUE_SUFFIX}-api"
swa_name="swa-rf-dev-${AZURE_UNIQUE_SUFFIX}"

actual_subscription="$(az account show --query id --output tsv)"
actual_tenant="$(az account show --query tenantId --output tsv)"
if [[ "$actual_subscription" != "$AZURE_SUBSCRIPTION_ID" || "$actual_tenant" != "$AZURE_TENANT_ID" ]]; then
  echo "Azure CLI is authenticated to a different subscription or tenant" >&2
  exit 3
fi
provisioning_state="$(az group show --name "$resource_group" --query properties.provisioningState --output tsv)"
if [[ "$provisioning_state" != "Succeeded" ]]; then
  echo "Resource group ${resource_group} is not ready: ${provisioning_state}" >&2
  exit 3
fi

resource_count() {
  local resource_type="$1"
  az resource list --resource-group "$resource_group" \
    --query "[?type=='${resource_type}'] | length(@)" --output tsv
}

require_count() {
  local resource_type="$1"
  local expected="$2"
  local actual
  actual="$(resource_count "$resource_type")"
  if [[ "$actual" != "$expected" ]]; then
    echo "Expected ${expected} ${resource_type} resources; found ${actual}" >&2
    exit 3
  fi
}

require_count Microsoft.ContainerRegistry/registries 1
require_count Microsoft.App/managedEnvironments 1
require_count Microsoft.Sql/servers 1
require_count Microsoft.KeyVault/vaults 1
require_count Microsoft.Storage/storageAccounts 4
# The isolated editorial pilot adds exactly one known identity when provisioned.
editorial_identity_count="$(az resource list --resource-group "$resource_group" \
  --query "[?type=='Microsoft.ManagedIdentity/userAssignedIdentities' && name=='id-rf-dev-${AZURE_UNIQUE_SUFFIX}-editorial' && tags.purpose=='editorial-html-pilot' && tags.application=='rise-funding-org' && tags.environment=='dev'] | length(@)" --output tsv)"
[[ "$editorial_identity_count" == 0 || "$editorial_identity_count" == 1 ]] || exit 3
require_count Microsoft.ManagedIdentity/userAssignedIdentities "$((5 + editorial_identity_count))"
require_count Microsoft.Web/staticSites 1
require_count Microsoft.Web/sites 2

if ! command -v jq >/dev/null; then
  echo "jq is required to verify the document-storage policy" >&2
  exit 2
fi

documents_storage_count="$(az storage account list --resource-group "$resource_group" \
  --query "[?tags.boundary=='private-documents'] | length(@)" --output tsv)"
if [[ "$documents_storage_count" != "1" ]]; then
  echo "Expected exactly one storage account tagged as the private-documents boundary" >&2
  exit 3
fi
documents_storage_name="$(az storage account list --resource-group "$resource_group" \
  --query "[?tags.boundary=='private-documents'].name | [0]" --output tsv)"
documents_storage_shape="$(az resource show --resource-group "$resource_group" \
  --name "$documents_storage_name" --resource-type Microsoft.Storage/storageAccounts --api-version 2023-05-01 \
  --query "properties | join('|', [to_string(allowBlobPublicAccess), to_string(allowSharedKeyAccess), to_string(defaultToOAuthAuthentication), minimumTlsVersion, to_string(supportsHttpsTrafficOnly), publicNetworkAccess])" \
  --output tsv)"
if [[ "$documents_storage_shape" != "false|false|true|TLS1_2|true|Enabled" ]]; then
  echo "The private document storage account has unsafe or drifted security settings" >&2
  exit 3
fi

frontend_hostname="$(az resource show --name "$swa_name" --resource-group "$resource_group" \
  --resource-type Microsoft.Web/staticSites --api-version 2025-03-01 \
  --query properties.defaultHostname --output tsv)"
if [[ ! "$frontend_hostname" =~ ^[a-z0-9-]+(\.[a-z0-9-]+)*\.azurestaticapps\.net$ ]]; then
  echo "The Static Web App hostname needed for storage CORS is unavailable" >&2
  exit 3
fi
expected_upload_origin="https://${frontend_hostname}"
documents_blob_resource_url="https://management.azure.com/subscriptions/${AZURE_SUBSCRIPTION_ID}/resourceGroups/${resource_group}/providers/Microsoft.Storage/storageAccounts/${documents_storage_name}/blobServices/default?api-version=2023-05-01"
documents_blob_json="$(az rest --method get --url "$documents_blob_resource_url" --output json)"
documents_blob_valid="$(jq -r --arg origin "$expected_upload_origin" --arg profile "$verification_profile" '
  (.properties.isVersioningEnabled == true) and
  (.properties.deleteRetentionPolicy.enabled == true) and
  (.properties.deleteRetentionPolicy.days == 14) and
  (.properties.containerDeleteRetentionPolicy.enabled == true) and
  (.properties.containerDeleteRetentionPolicy.days == 14) and
  (if $profile == "imports-only" or $profile == "on-demand-imports" then .properties.cors.corsRules == [] else
  ((.properties.cors.corsRules | length) == 1) and
  (.properties.cors.corsRules[0] as $rule |
    (($rule.allowedOrigins | sort) == [$origin]) and
    (($rule.allowedMethods | sort) == ["PUT"]) and
    (($rule.allowedHeaders | sort) == ["content-type", "if-none-match", "x-ms-blob-type", "x-ms-client-request-id", "x-ms-version"]) and
    (($rule.exposedHeaders | sort) == ["etag", "x-ms-request-id", "x-ms-version-id"]) and
    ($rule.maxAgeInSeconds == 300)) end)
' <<<"$documents_blob_json")"
if [[ "$documents_blob_valid" != "true" ]]; then
  echo "The private document Blob service has unsafe versioning, retention or CORS settings" >&2
  exit 3
fi

documents_containers_url="https://management.azure.com/subscriptions/${AZURE_SUBSCRIPTION_ID}/resourceGroups/${resource_group}/providers/Microsoft.Storage/storageAccounts/${documents_storage_name}/blobServices/default/containers?api-version=2023-05-01"
documents_containers_json="$(az rest --method get --url "$documents_containers_url" --output json)"
documents_containers_valid="$(jq -r --arg profile "$verification_profile" '
  . as $response |
  all(.value[]; (.properties.publicAccess // "None") == "None") and
  (if $profile == "imports-only" or $profile == "on-demand-imports" then
    ([.value[].name] | sort) == ["dataprotection", "fp-source-incoming", "fp-source-quarantine", "fp-source-trusted"]
  else
  all(
    ["fp-source-incoming", "fp-source-quarantine", "fp-source-trusted", "fp-project-incoming", "fp-project-quarantine", "fp-project-trusted"][];
    . as $required |
    ([$response.value[] |
      select(.name == $required and ((.properties.publicAccess // "None") == "None"))] |
      length) == 1
  ) end)
' <<<"$documents_containers_json")"
if [[ "$documents_containers_valid" != "true" ]]; then
  echo "A required source/project container is missing, duplicated or publicly accessible" >&2
  exit 3
fi

documents_lifecycle_url="https://management.azure.com/subscriptions/${AZURE_SUBSCRIPTION_ID}/resourceGroups/${resource_group}/providers/Microsoft.Storage/storageAccounts/${documents_storage_name}/managementPolicies/default?api-version=2023-05-01"
documents_lifecycle_json="$(az rest --method get --url "$documents_lifecycle_url" --output json)"
documents_lifecycle_valid="$(jq -r --arg profile "$verification_profile" '
  def one_rule($name):
    [.properties.policy.rules[] | select(.name == $name)] |
    if length == 1 then .[0] else null end;
  one_rule("delete-abandoned-source-uploads") as $source |
  one_rule("delete-abandoned-project-asset-uploads") as $project |
  one_rule("delete-project-asset-versions") as $versions |
  ($source != null and $source.enabled == true and $source.type == "Lifecycle" and
    $source.definition.actions.baseBlob.delete.daysAfterModificationGreaterThan == 1 and
    $source.definition.actions.version.delete.daysAfterCreationGreaterThan == 14 and
    ($source.definition.filters.blobTypes | sort) == ["blockBlob"] and
    ($source.definition.filters.prefixMatch | sort) == ["fp-source-incoming/uploads/"]) and
  (if $profile == "imports-only" or $profile == "on-demand-imports" then
    [.properties.policy.rules[].name] == ["delete-abandoned-source-uploads"]
  else
  ($project != null and $project.enabled == true and $project.type == "Lifecycle" and
    $project.definition.actions.baseBlob.delete.daysAfterModificationGreaterThan == 1 and
    ($project.definition.filters.blobTypes | sort) == ["blockBlob"] and
    ($project.definition.filters.prefixMatch | sort) == ["fp-project-incoming/"]) and
  ($versions != null and $versions.enabled == true and $versions.type == "Lifecycle" and
    $versions.definition.actions.version.delete.daysAfterCreationGreaterThan == 14 and
    ($versions.definition.filters.blobTypes | sort) == ["blockBlob"] and
    ($versions.definition.filters.prefixMatch | sort) == ["fp-project-incoming/", "fp-project-quarantine/", "fp-project-trusted/"]) end)
' <<<"$documents_lifecycle_json")"
if [[ "$documents_lifecycle_valid" != "true" ]]; then
  echo "The private document lifecycle policy is missing or has drifted" >&2
  exit 3
fi

registry_name="$(az acr list --resource-group "$resource_group" --query '[0].name' --output tsv)"
registry_id="$(az acr show --name "$registry_name" --resource-group "$resource_group" --query id --output tsv)"
registry_server="$(az acr show --name "$registry_name" --resource-group "$resource_group" --query loginServer --output tsv)"
registry_admin="$(az acr show --name "$registry_name" --resource-group "$resource_group" --query adminUserEnabled --output tsv)"
if [[ "$registry_admin" != "false" ]]; then
  echo "ACR admin user must remain disabled" >&2
  exit 3
fi

api_principal_id="$(az identity show --name "$api_identity_name" --resource-group "$resource_group" --query principalId --output tsv)"
acr_pull_count="$(az role assignment list --assignee-object-id "$api_principal_id" --scope "$registry_id" \
  --query "[?roleDefinitionName=='AcrPull'] | length(@)" --output tsv)"
if [[ "$acr_pull_count" != "1" ]]; then
  echo "API identity must have exactly one AcrPull assignment on the dev registry" >&2
  exit 3
fi

sql_server_name="$(az sql server list --resource-group "$resource_group" --query '[0].name' --output tsv)"
sql_server_location="$(az sql server show --resource-group "$resource_group" --name "$sql_server_name" --query location --output tsv)"
if [[ "$sql_server_location" != "$AZURE_SQL_LOCATION" ]]; then
  echo "Unexpected Azure SQL location: ${sql_server_location}" >&2
  exit 3
fi
database_name="$(az sql db list --resource-group "$resource_group" --server "$sql_server_name" \
  --query "[?name!='master'].name | [0]" --output tsv)"
if [[ "$database_name" != "risefunding-dev" ]]; then
  echo "Expected only the dedicated risefunding-dev database; found ${database_name}" >&2
  exit 3
fi
sql_shape="$(az sql db show --resource-group "$resource_group" --server "$sql_server_name" \
  --name "$database_name" --query "join('|', [currentServiceObjectiveName, to_string(sku.capacity), to_string(autoPauseDelay), to_string(minCapacity)])" --output tsv)"
if [[ "$sql_shape" != "GP_S_Gen5_1|1|60|0.5" ]]; then
  echo "Unexpected SQL serverless configuration: ${sql_shape}" >&2
  exit 3
fi
retention_shape="$(az sql db str-policy show --resource-group "$resource_group" \
  --server "$sql_server_name" --name "$database_name" \
  --query "join('|', [to_string(retentionDays), to_string(diffBackupIntervalInHours)])" --output tsv)"
if [[ "$retention_shape" != "7|12" ]]; then
  echo "Unexpected SQL short-term retention policy: ${retention_shape}" >&2
  exit 3
fi

for function_name in "func-rf-dev-${AZURE_UNIQUE_SUFFIX}-general" "func-rf-dev-${AZURE_UNIQUE_SUFFIX}-extract"; do
  maximum_instances="$(az resource show --resource-group "$resource_group" --resource-type Microsoft.Web/sites \
    --name "$function_name" --api-version 2024-04-01 \
    --query properties.functionAppConfig.scaleAndConcurrency.maximumInstanceCount --output tsv)"
  if [[ "$maximum_instances" != "1" ]]; then
    echo "${function_name} must remain capped at one on-demand instance in dev" >&2
    exit 3
  fi

  for publishing_endpoint in scm ftp; do
    basic_auth_allowed="$(az rest --method get \
      --url "https://management.azure.com/subscriptions/${AZURE_SUBSCRIPTION_ID}/resourceGroups/${resource_group}/providers/Microsoft.Web/sites/${function_name}/basicPublishingCredentialsPolicies/${publishing_endpoint}?api-version=2024-04-01" \
      --query properties.allow --output tsv)"
    if [[ "$basic_auth_allowed" != "false" ]]; then
      echo "${function_name} ${publishing_endpoint} basic publishing credentials must be disabled" >&2
      exit 3
    fi
  done
done

verify_disabled_function_settings() {
  local function_app_name="$1"
  shift
  local expected_settings
  local actual_settings

  expected_settings="$(printf '%s\n' "$@" | LC_ALL=C sort)"
  if [[ "$verification_profile" == 'imports-only' && "$function_app_name" == "func-rf-dev-${AZURE_UNIQUE_SUFFIX}-general" ]]; then
    for import_function in ImportOutboxDispatcherFunction ImportQueueFunction ImportSchedulerFunction; do
      expected_settings="${expected_settings/AzureWebJobs.${import_function}.Disabled=true/AzureWebJobs.${import_function}.Disabled=false}"
    done
  elif [[ "$verification_profile" == 'on-demand-imports' && "$function_app_name" == "func-rf-dev-${AZURE_UNIQUE_SUFFIX}-general" ]]; then
    expected_settings="${expected_settings/AzureWebJobs.ImportQueueFunction.Disabled=true/AzureWebJobs.ImportQueueFunction.Disabled=false}"
  fi
  actual_settings="$(az functionapp config appsettings list \
    --resource-group "$resource_group" \
    --name "$function_app_name" \
    --query "[?ends_with(name, '.Disabled')].[name, value]" \
    --output tsv | while IFS=$'\t' read -r name value; do
      [[ -n "$name" ]] && printf '%s=%s\n' "$name" "$value"
    done | LC_ALL=C sort)"

  if [[ "$actual_settings" != "$expected_settings" ]]; then
    echo "${function_app_name} does not have the exact reviewed trigger-disable settings" >&2
    exit 3
  fi
}

verify_disabled_function_settings "func-rf-dev-${AZURE_UNIQUE_SUFFIX}-general" \
  'AzureWebJobs.AiExplanationProcessingFunction.Disabled=true' \
  'AzureWebJobs.AlertDeliveryFunction.Disabled=true' \
  'AzureWebJobs.AlertScheduleFunction.Disabled=true' \
  'AzureWebJobs.BillingReconciliationFunction.Disabled=true' \
  'AzureWebJobs.BillingWebhookProcessingFunction.Disabled=true' \
  'AzureWebJobs.ContentRetentionFunction.Disabled=true' \
  'AzureWebJobs.DefenderEventGridFunction.Disabled=true' \
  'AzureWebJobs.DefenderScanWatchdogFunction.Disabled=true' \
  'AzureWebJobs.ProjectAssetDefenderEventGridFunction.Disabled=true' \
  'AzureWebJobs.ProjectAssetDefenderScanWatchdogFunction.Disabled=true' \
  'AzureWebJobs.HealthFunction.Disabled=true' \
  'AzureWebJobs.ImportOutboxDispatcherFunction.Disabled=true' \
  'AzureWebJobs.ImportQueueFunction.Disabled=true' \
  'AzureWebJobs.ImportSchedulerFunction.Disabled=true' \
  'AzureWebJobs.ProjectAssetContentRetentionFunction.Disabled=true' \
  'AzureWebJobs.SemanticProcessingFunction.Disabled=true' \
  'AzureWebJobs.SourceDocumentContentRetentionFunction.Disabled=true'

verify_disabled_function_settings "func-rf-dev-${AZURE_UNIQUE_SUFFIX}-extract" \
  'AzureWebJobs.SourceDocumentExtractionQueueFunction.Disabled=true' \
  'AzureWebJobs.SourceDocumentExtractionWatchdogFunction.Disabled=true'

if [[ "$verification_profile" == 'imports-only' || "$verification_profile" == 'on-demand-imports' ]]; then
  # Missing API flag resolves to false in the application. The newly published
  # worker must carry an explicit false flag before any new function is indexed.
  api_asset_flags="$(az resource show --name "$api_name" --resource-group "$resource_group" \
    --resource-type Microsoft.App/containerApps --api-version 2025-01-01 \
    --query "properties.template.containers[0].env[?name=='PROJECT_ASSETS_ENABLED' || name=='ProjectAssets__Enabled'].{name:name,value:value,secretRef:secretRef}" --output json)"
  worker_asset_flags="$(az functionapp config appsettings list --resource-group "$resource_group" \
    --name "func-rf-dev-${AZURE_UNIQUE_SUFFIX}-general" \
    --query "[?name=='PROJECT_ASSETS_ENABLED' || name=='ProjectAssets__Enabled'].{name:name,value:value}" --output json)"
  jq -e 'all(.[]; .value == "false" and .secretRef == null)' <<< "$api_asset_flags" >/dev/null || { echo 'Project assets must remain disabled in the API.' >&2; exit 3; }
  jq -e 'all(.[]; .value == "false") and ([.[] | select(.name == "PROJECT_ASSETS_ENABLED")] | length) == 1' <<< "$worker_asset_flags" >/dev/null || { echo 'Project assets must remain explicitly disabled in the worker.' >&2; exit 3; }
  echo 'Verified import code-release boundary; upload/Defender activation remains pending.'
fi

if [[ "$verification_profile" == 'on-demand-imports' ]]; then
  worker_on_demand="$(az functionapp config appsettings list --resource-group "$resource_group" \
    --name "func-rf-dev-${AZURE_UNIQUE_SUFFIX}-general" \
    --query "[?name=='ImportWorkers__OnDemandOnly'].value | [0]" --output tsv)"
  [[ "$worker_on_demand" == 'true' ]] || { echo 'On-demand imports require the explicit SQL timer guard.' >&2; exit 3; }
  import_storage="$(az functionapp config appsettings list --resource-group "$resource_group" \
    --name "func-rf-dev-${AZURE_UNIQUE_SUFFIX}-general" \
    --query "[?name=='AzureWebJobsStorage__accountName'].value | [0]" --output tsv)"
  import_sender_client="$(az identity show --name "$api_identity_name" --resource-group "$resource_group" --query clientId --output tsv)"
  import_api_settings="$(az resource show --name "$api_name" --resource-group "$resource_group" \
    --resource-type Microsoft.App/containerApps --api-version 2025-01-01 \
    --query "properties.template.containers[0].env[?starts_with(name, 'ImportDispatch__')].{name:name,value:value,secretRef:secretRef}" --output json)"
  jq -e --arg endpoint "https://${import_storage}.queue.core.windows.net" --arg client "$import_sender_client" '
    all(.[]; .secretRef == null) and
    ([.[] | select(.name == "ImportDispatch__Enabled") | .value] == ["true"]) and
    ([.[] | select(.name == "ImportDispatch__QueueServiceUri") | .value] == [$endpoint]) and
    ([.[] | select(.name == "ImportDispatch__ManagedIdentityClientId") | .value] == [$client]) and
    all(.[] | select(.name == "ImportDispatch__UseDevelopmentStorage"); .value == "false")
  ' <<< "$import_api_settings" >/dev/null || { echo 'Import API queue configuration drifted.' >&2; exit 3; }
fi

if [[ "$stage" == "api" || "$stage" == "frontend" ]]; then
  require_count Microsoft.App/containerApps 1
  api_shape="$(az resource show --name "$api_name" --resource-group "$resource_group" \
    --resource-type Microsoft.App/containerApps --api-version 2025-01-01 \
    --query "join('|', [to_string(properties.template.scale.minReplicas), to_string(properties.template.scale.maxReplicas), properties.provisioningState])" \
    --output tsv)"
  if [[ "$api_shape" != "${expected_min_replicas}|1|Succeeded" ]]; then
    echo "Unexpected Container App scale/state: ${api_shape}" >&2
    exit 3
  fi

  api_image="$(az resource show --name "$api_name" --resource-group "$resource_group" \
    --resource-type Microsoft.App/containerApps --api-version 2025-01-01 \
    --query 'properties.template.containers[0].image' --output tsv)"
  api_digest="${api_image#${registry_server}/rise-funding-api@}"
  if [[ "$api_image" != "${registry_server}/rise-funding-api@"* ||
        ! "$api_digest" =~ ^sha256:[0-9a-f]{64}$ ]]; then
    echo "Container App image is not the expected dev ACR repository pinned to an OCI digest" >&2
    exit 3
  fi

  identity_count="$(az resource show --name "$api_name" --resource-group "$resource_group" \
    --resource-type Microsoft.App/containerApps --api-version 2025-01-01 \
    --query 'keys(identity.userAssignedIdentities) | length(@)' --output tsv)"
  if [[ "$identity_count" != "1" ]]; then
    echo "Container App must have exactly one user-assigned identity" >&2
    exit 3
  fi
  expected_api_identity_id="$(az identity show --name "$api_identity_name" --resource-group "$resource_group" --query id --output tsv)"
  attached_api_identity_id="$(az resource show --name "$api_name" --resource-group "$resource_group" \
    --resource-type Microsoft.App/containerApps --api-version 2025-01-01 \
    --query 'keys(identity.userAssignedIdentities)[0]' --output tsv)"
  if [[ "$attached_api_identity_id" != "$expected_api_identity_id" ]]; then
    echo "Container App is not attached to the exact expected API identity" >&2
    exit 3
  fi

  revision_shape="$(az resource show --name "$api_name" --resource-group "$resource_group" \
    --resource-type Microsoft.App/containerApps --api-version 2025-01-01 \
    --query "join('|', [to_string(properties.configuration.ingress.external), properties.latestRevisionName, properties.latestReadyRevisionName])" \
    --output tsv)"
  IFS='|' read -r ingress_external latest_revision ready_revision <<<"$revision_shape"
  if [[ "$ingress_external" != "true" || -z "$latest_revision" || "$latest_revision" != "$ready_revision" ]]; then
    echo "Container App ingress or latest ready revision is not healthy: ${revision_shape}" >&2
    exit 3
  fi

  fqdn="$(az resource show --name "$api_name" --resource-group "$resource_group" \
    --resource-type Microsoft.App/containerApps --api-version 2025-01-01 \
    --query properties.configuration.ingress.fqdn --output tsv)"
  curl_options=(--fail --silent --show-error --connect-timeout 10 --max-time 30 --retry 5 --retry-delay 5 --retry-all-errors --retry-max-time 120)
  curl "${curl_options[@]}" "https://${fqdn}/health" >/dev/null
  # Measure one catalog request so a client-side retry cannot hide a failed cold start.
  # ARM status does not open a SQL connection or wake the paused database.
  catalog_database_state="$(az sql db show --resource-group "$resource_group" --server "$sql_server_name" \
    --name "$database_name" --query status --output tsv)"
  echo "SQL state before first catalog request: ${catalog_database_state}"
  curl --fail --silent --show-error --connect-timeout 10 --max-time 120 --retry 0 \
    --output /dev/null --write-out 'First catalog request: HTTP %{http_code}, %{time_total}s\n' \
    "https://${fqdn}/api/v1/funding-opportunities/?pageNumber=1&pageSize=1"
  echo "API liveness, SQL connectivity and public catalog permission OK: https://${fqdn}"
fi

if [[ "$stage" == "frontend" ]]; then
  command -v jq >/dev/null

  swa_shape="$(az resource show --name "$swa_name" --resource-group "$resource_group" \
    --resource-type Microsoft.Web/staticSites --api-version 2025-03-01 \
    --query "join('|', [properties.defaultHostname, sku.name, properties.deploymentAuthPolicy, properties.stagingEnvironmentPolicy, to_string(properties.allowConfigFileUpdates), properties.publicNetworkAccess])" \
    --output tsv)"
  IFS='|' read -r swa_hostname swa_sku deployment_auth_policy staging_policy config_updates public_network <<<"$swa_shape"
  if [[ ! "$swa_hostname" =~ ^[a-z0-9-]+(\.[a-z0-9-]+)*\.azurestaticapps\.net$ ]] ||
     [[ "$swa_sku" != "Free" || "$deployment_auth_policy" != "DeploymentToken" ||
        "$staging_policy" != "Disabled" || "$config_updates" != "true" ||
        "$public_network" != "Enabled" ]]; then
    echo "Unexpected Static Web App hostname, SKU or security policy" >&2
    exit 3
  fi

  frontend_origin="https://${swa_hostname}"
  configured_frontend="$(az resource show --name "$api_name" --resource-group "$resource_group" \
    --resource-type Microsoft.App/containerApps --api-version 2025-01-01 \
    --query "properties.template.containers[0].env[?name=='FRONTEND_BASE_URL'].value | [0]" --output tsv)"
  configured_cors="$(az resource show --name "$api_name" --resource-group "$resource_group" \
    --resource-type Microsoft.App/containerApps --api-version 2025-01-01 \
    --query "properties.template.containers[0].env[?name=='ALLOWED_CORS_ORIGINS'].value | [0]" --output tsv)"
  if [[ "$configured_frontend" != "$frontend_origin" || "$configured_cors" != "$frontend_origin" ]]; then
    echo "The API frontend URL and CORS origin must exactly match the deployed Static Web App" >&2
    exit 3
  fi

  verification_dir="$(mktemp -d "${TMPDIR:-/tmp}/rf-frontend-verify.XXXXXX")"
  metadata_body="${verification_dir}/deploy-meta.json"
  root_body="${verification_dir}/root.html"
  root_headers="${verification_dir}/root.headers"
  deep_body="${verification_dir}/deep.html"
  cors_body="${verification_dir}/cors.json"
  cors_headers="${verification_dir}/cors.headers"
  preflight_headers="${verification_dir}/preflight.headers"
  cleanup_frontend_verification() {
    rm -f -- "$metadata_body" "$root_body" "$root_headers" "$deep_body" "$cors_body" "$cors_headers" "$preflight_headers"
    rmdir "$verification_dir" 2>/dev/null || true
  }
  trap cleanup_frontend_verification EXIT

  published_sha=""
  for _ in {1..12}; do
    if curl --fail --silent --show-error --location --connect-timeout 10 --max-time 20 \
        "${frontend_origin}/deploy-meta.json?commit=${expected_frontend_release_sha}" \
        --output "$metadata_body"; then
      published_sha="$(jq -r '.commitSha // empty' "$metadata_body" 2>/dev/null || true)"
    else
      published_sha=""
    fi
    if [[ "$published_sha" == "$expected_frontend_release_sha" ]]; then
      break
    fi
    sleep 10
  done
  if [[ "$published_sha" != "$expected_frontend_release_sha" ]]; then
    echo "Static Web Apps did not expose the expected frontend commit before the verification deadline" >&2
    exit 3
  fi

  curl "${curl_options[@]}" --location --dump-header "$root_headers" \
    "${frontend_origin}/?commit=${expected_frontend_release_sha}" --output "$root_body"
  curl "${curl_options[@]}" --location \
    "${frontend_origin}/funding?commit=${expected_frontend_release_sha}" --output "$deep_body"
  if ! grep -Fqi '<!doctype html>' "$root_body" || ! grep -Fq 'id="root"' "$root_body" ||
     ! grep -Fqi '<!doctype html>' "$deep_body" || ! grep -Fq 'id="root"' "$deep_body"; then
    echo "The frontend root or SPA deep-link fallback did not return the application shell" >&2
    exit 3
  fi

  equals_case_insensitive() {
    local left="$1"
    local right="$2"
    local restore_nocasematch="false"
    if ! shopt -q nocasematch; then
      shopt -s nocasematch
      restore_nocasematch="true"
    fi

    local matches="false"
    if [[ "$left" == "$right" ]]; then
      matches="true"
    fi

    if [[ "$restore_nocasematch" == "true" ]]; then
      shopt -u nocasematch
    fi
    if [[ "$matches" == "true" ]]; then
      return 0
    fi
    return 1
  }

  response_header_value() {
    local header_file="$1"
    local header_name="$2"
    local line
    local field_name
    local value
    local matched_value=""
    while IFS= read -r line || [[ -n "$line" ]]; do
      line="${line%$'\r'}"
      [[ "$line" == *:* ]] || continue
      field_name="${line%%:*}"
      if equals_case_insensitive "$field_name" "$header_name"; then
        value="${line#*:}"
        value="${value#"${value%%[![:space:]]*}"}"
        value="${value%"${value##*[![:space:]]}"}"
        matched_value="$value"
      fi
    done < "$header_file"
    printf '%s\n' "$matched_value"
    return 0
  }

  csv_contains_case_insensitive() {
    local csv="$1"
    local expected_value="$2"
    local item
    local IFS=','
    for item in $csv; do
      item="${item#"${item%%[![:space:]]*}"}"
      item="${item%"${item##*[![:space:]]}"}"
      if equals_case_insensitive "$item" "$expected_value"; then
        return 0
      fi
    done
    return 1
  }

  require_exact_header() {
    local header_file="$1"
    local header_name="$2"
    local expected_value="$3"
    local actual_value
    actual_value="$(response_header_value "$header_file" "$header_name")"
    if [[ "$actual_value" != "$expected_value" ]]; then
      echo "Unexpected or missing ${header_name} response header" >&2
      exit 3
    fi
  }

  require_exact_header "$root_headers" "X-Content-Type-Options" "nosniff"
  require_exact_header "$root_headers" "X-Frame-Options" "DENY"
  require_exact_header "$root_headers" "Referrer-Policy" "strict-origin-when-cross-origin"
  require_exact_header "$root_headers" "Permissions-Policy" "camera=(), geolocation=(), microphone=()"

  curl "${curl_options[@]}" --location --header "Origin: ${frontend_origin}" \
    --dump-header "$cors_headers" \
    "https://${fqdn}/api/v1/funding-opportunities/?pageNumber=1&pageSize=1" \
    --output "$cors_body"
  jq -e '.items | type == "array"' "$cors_body" >/dev/null
  require_exact_header "$cors_headers" "Access-Control-Allow-Origin" "$frontend_origin"
  require_exact_header "$cors_headers" "Access-Control-Allow-Credentials" "true"

  curl "${curl_options[@]}" --request OPTIONS --header "Origin: ${frontend_origin}" \
    --header "Access-Control-Request-Method: GET" \
    --header "Access-Control-Request-Headers: authorization,content-type" \
    --dump-header "$preflight_headers" \
    "https://${fqdn}/api/v1/funding-opportunities/?pageNumber=1&pageSize=1" \
    --output /dev/null
  require_exact_header "$preflight_headers" "Access-Control-Allow-Origin" "$frontend_origin"
  require_exact_header "$preflight_headers" "Access-Control-Allow-Credentials" "true"
  allowed_methods="$(response_header_value "$preflight_headers" "Access-Control-Allow-Methods")"
  allowed_headers="$(response_header_value "$preflight_headers" "Access-Control-Allow-Headers")"
  if ! csv_contains_case_insensitive "$allowed_methods" "GET" ||
     ! csv_contains_case_insensitive "$allowed_headers" "authorization" ||
     ! csv_contains_case_insensitive "$allowed_headers" "content-type"; then
    echo "The API CORS preflight did not allow the required method and headers" >&2
    exit 3
  fi

  echo "Frontend commit, SPA fallback, security headers and API CORS GET/preflight OK: ${frontend_origin}"
  echo "Technical preview only: persistent cross-site auth and direct PDF upload remain outside this smoke."
fi

echo "Azure dev verification passed for stage=${stage}, resourceGroup=${resource_group}."
