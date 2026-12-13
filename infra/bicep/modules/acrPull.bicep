// AcrPull på et eksisterende Azure Container Registry (deployes i ACR'ens resource group).
@description('Navn på eksisterende ACR.')
param registryName string

@description('Principal-ID for den managed identity, der skal pulle images.')
param principalId string

// Indbygget rolle »AcrPull«.
var acrPullRoleId = '7f951dda-4ed3-4680-a7ca-43d58cfc8b0b'

resource registry 'Microsoft.ContainerRegistry/registries@2023-07-01' existing = {
  name: registryName
}

resource acrPull 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(registry.id, principalId, acrPullRoleId)
  scope: registry
  properties: {
    principalId: principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', acrPullRoleId)
  }
}

output loginServer string = registry.properties.loginServer
output assignmentId string = acrPull.id
