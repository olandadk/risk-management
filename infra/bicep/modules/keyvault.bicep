// Key Vault med RBAC-autorisation og soft delete. Purge protection i prod (kan ikke slås fra igen).
// Secrets oprettes manuelt (se README) – ingen secretværdier i Bicep eller parameterfiler.
param location string

@description('Key Vault-navn (3–24 tegn, globalt unikt).')
@minLength(3)
@maxLength(24)
param name string

param tags object

@description('Purge protection (anbefales/krævet i prod).')
param enablePurgeProtection bool

@description('Soft delete-retention (dage).')
@minValue(7)
@maxValue(90)
param softDeleteRetentionInDays int

@description('Principal-ID for den managed identity, der skal læse secrets.')
param readerPrincipalId string

// Indbygget rolle »Key Vault Secrets User«.
var keyVaultSecretsUserRoleId = '4633458b-17de-408a-b874-0445c86b69e6'

resource vault 'Microsoft.KeyVault/vaults@2023-07-01' = {
  name: name
  location: location
  tags: tags
  properties: {
    tenantId: subscription().tenantId
    sku: {
      family: 'A'
      name: 'standard'
    }
    enableRbacAuthorization: true
    enableSoftDelete: true
    softDeleteRetentionInDays: softDeleteRetentionInDays
    // Purge protection kan kun sættes til true; false skal udelades (null).
    enablePurgeProtection: enablePurgeProtection ? true : null
    publicNetworkAccess: 'Enabled'
    networkAcls: {
      bypass: 'AzureServices'
      defaultAction: 'Allow'
    }
  }
}

resource secretsUser 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(vault.id, readerPrincipalId, keyVaultSecretsUserRoleId)
  scope: vault
  properties: {
    principalId: readerPrincipalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', keyVaultSecretsUserRoleId)
  }
}

output name string = vault.name
output uri string = vault.properties.vaultUri
output secretsUserAssignmentId string = secretsUser.id
