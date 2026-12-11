// Isolated HTML pilot. Reuses existing resources; does not redeploy API, SQL or Functions.
param location string = resourceGroup().location
param dataStorageName string
param apiIdentityName string
param environmentName string
param containerRegistryName string
param keyVaultName string
param workerIdentityName string
param jobName string
param deployJob bool = false
@description('Immutable ACR repository@sha256 reference, required when deployJob is true.')
param image string = ''
@description('Exact Key Vault secret version URI, never the secret value.')
param openAiSecretVersionUri string = ''
@description('Explicit UTC pilot expiry. The worker refuses capture and paid calls after this time.')
param approvalExpiresAtUtc string

var tags = { application: 'rise-funding-org', environment: 'dev', managedBy: 'bicep', purpose: 'editorial-html-pilot' }
var blobRole = subscriptionResourceId('Microsoft.Authorization/roleDefinitions', 'ba92f5b4-2d11-453d-a403-e96b0029c9fe')
var senderRole = subscriptionResourceId('Microsoft.Authorization/roleDefinitions', 'c6a89b2d-59bc-44d0-9896-0f6e12d7b80a')
var processorRole = subscriptionResourceId('Microsoft.Authorization/roleDefinitions', '8a0f0c08-91a1-4084-bc3d-661d67233fed')
var queueReaderRole = subscriptionResourceId('Microsoft.Authorization/roleDefinitions', '19e7f393-937e-4f77-808e-94535e297925')
var pullRole = subscriptionResourceId('Microsoft.Authorization/roleDefinitions', '7f951dda-4ed3-4680-a7ca-43fe172d538d')
var secretRole = subscriptionResourceId('Microsoft.Authorization/roleDefinitions', '4633458b-17de-408a-b874-0445c86b69e6')
resource storage 'Microsoft.Storage/storageAccounts@2023-05-01' existing = { name: dataStorageName }
resource blobs 'Microsoft.Storage/storageAccounts/blobServices@2023-05-01' existing = { parent: storage, name: 'default' }
resource queues 'Microsoft.Storage/storageAccounts/queueServices@2023-05-01' existing = { parent: storage, name: 'default' }
resource container 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = {
  parent: blobs
  name: 'editorial-captures'
  properties: { publicAccess: 'None' }
}
resource queue 'Microsoft.Storage/storageAccounts/queueServices/queues@2023-05-01' = { parent: queues, name: 'editorial-captures' }
resource api 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' existing = { name: apiIdentityName }
resource worker 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = { name: workerIdentityName, location: location, tags: tags }
resource environment 'Microsoft.App/managedEnvironments@2025-01-01' existing = { name: environmentName }
resource registry 'Microsoft.ContainerRegistry/registries@2025-11-01' existing = { name: containerRegistryName }
resource vault 'Microsoft.KeyVault/vaults@2023-07-01' existing = { name: keyVaultName }
resource secret 'Microsoft.KeyVault/vaults/secrets@2023-07-01' existing = { parent: vault, name: 'editorial-openai-api-key' }
resource apiBlobs 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: container
  name: guid(container.id, api.id, blobRole)
  properties: { principalId: api.properties.principalId, principalType: 'ServicePrincipal', roleDefinitionId: blobRole }
}
resource apiQueue 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: queue
  name: guid(queue.id, api.id, senderRole)
  properties: { principalId: api.properties.principalId, principalType: 'ServicePrincipal', roleDefinitionId: senderRole }
}
resource workerBlobs 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: container
  name: guid(container.id, worker.id, blobRole)
  properties: { principalId: worker.properties.principalId, principalType: 'ServicePrincipal', roleDefinitionId: blobRole }
}
resource workerQueue 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: queue
  name: guid(queue.id, worker.id, processorRole)
  properties: { principalId: worker.properties.principalId, principalType: 'ServicePrincipal', roleDefinitionId: processorRole }
}
resource workerQueueProperties 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: queue
  name: guid(queue.id, worker.id, queueReaderRole)
  properties: { principalId: worker.properties.principalId, principalType: 'ServicePrincipal', roleDefinitionId: queueReaderRole }
}
resource workerRegistry 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: registry
  name: guid(registry.id, worker.id, pullRole)
  properties: { principalId: worker.properties.principalId, principalType: 'ServicePrincipal', roleDefinitionId: pullRole }
}
resource workerSecret 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: secret
  name: guid(secret.id, worker.id, secretRole)
  properties: { principalId: worker.properties.principalId, principalType: 'ServicePrincipal', roleDefinitionId: secretRole }
}
resource job 'Microsoft.App/jobs@2025-01-01' = if (deployJob) {
  name: jobName
  location: location
  tags: tags
  identity: { type: 'UserAssigned', userAssignedIdentities: { '${worker.id}': {} } }
  properties: {
    environmentId: environment.id
    configuration: {
      triggerType: 'Event'
      replicaTimeout: 600
      replicaRetryLimit: 0
      registries: [{ server: registry.properties.loginServer, identity: worker.id }]
      secrets: [{ name: 'openai-key', keyVaultUrl: openAiSecretVersionUri, identity: worker.id }]
      eventTriggerConfig: {
        parallelism: 1
        replicaCompletionCount: 1
        scale: {
          minExecutions: 0
          maxExecutions: 1
          pollingInterval: 30
          rules: [{ name: 'editorial-queue', type: 'azure-queue', identity: worker.id, metadata: { accountName: storage.name, queueName: queue.name, queueLength: '1' } }]
        }
      }
    }
    template: {
      containers: [{
        name: 'editorial'
        image: image
        resources: { cpu: json('0.5'), memory: '1Gi' }
        env: [
          { name: 'AZURE_CLIENT_ID', value: worker.properties.clientId }
          { name: 'EDITORIAL_BLOB_URI', value: storage.properties.primaryEndpoints.blob }
          { name: 'EDITORIAL_QUEUE_URI', value: storage.properties.primaryEndpoints.queue }
          { name: 'EDITORIAL_APPROVAL_EXPIRES', value: approvalExpiresAtUtc }
          { name: 'OPENAI_API_KEY', secretRef: 'openai-key' }
        ]
      }]
    }
  }
  dependsOn: [workerRegistry, workerSecret, workerQueue, workerQueueProperties, workerBlobs]
}
output blobServiceUri string = storage.properties.primaryEndpoints.blob
output queueServiceUri string = storage.properties.primaryEndpoints.queue
output apiClientId string = api.properties.clientId
output workerClientId string = worker.properties.clientId
output workerPrincipalId string = worker.properties.principalId
output jobResourceId string = deployJob ? job!.id : ''
