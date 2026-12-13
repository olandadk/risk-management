// Container Apps managed environment (workload profiles, VNet-integreret) med logs til Log Analytics.
param location string
param baseName string
param tags object

@description('Log Analytics-workspace i samme resource group.')
param logAnalyticsWorkspaceName string

@description('Infrastruktursubnet (delegeret til Microsoft.App/environments).')
param infrastructureSubnetId string

@description('Zone redundancy (kræver VNet; anbefales i prod).')
param zoneRedundant bool

resource workspace 'Microsoft.OperationalInsights/workspaces@2023-09-01' existing = {
  name: logAnalyticsWorkspaceName
}

resource environment 'Microsoft.App/managedEnvironments@2024-03-01' = {
  name: 'cae-${baseName}'
  location: location
  tags: tags
  properties: {
    appLogsConfiguration: {
      destination: 'log-analytics'
      logAnalyticsConfiguration: {
        customerId: workspace.properties.customerId
        sharedKey: workspace.listKeys().primarySharedKey
      }
    }
    vnetConfiguration: {
      infrastructureSubnetId: infrastructureSubnetId
      internal: false
    }
    workloadProfiles: [
      {
        name: 'Consumption'
        workloadProfileType: 'Consumption'
      }
    ]
    zoneRedundant: zoneRedundant
  }
}

output id string = environment.id
output name string = environment.name
output defaultDomain string = environment.properties.defaultDomain
