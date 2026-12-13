// VNet til Container Apps-miljøet (workload profiles) og et delegeret subnet til PostgreSQL Flexible Server
// (private access) samt den private DNS-zone, som serveren registreres i.
param location string
param baseName string
param tags object

@description('Adresserum for VNet.')
param addressPrefix string

@description('Subnet til Container Apps-miljøet (min. /27, delegeret til Microsoft.App/environments).')
param containerAppsSubnetPrefix string

@description('Subnet til PostgreSQL Flexible Server (delegeret til Microsoft.DBforPostgreSQL/flexibleServers).')
param postgresSubnetPrefix string

@description('Opret delegeret PostgreSQL-subnet og privat DNS-zone (private access).')
param postgresPrivateAccess bool

resource vnet 'Microsoft.Network/virtualNetworks@2024-05-01' = {
  name: 'vnet-${baseName}'
  location: location
  tags: tags
  properties: {
    addressSpace: {
      addressPrefixes: [
        addressPrefix
      ]
    }
    subnets: concat(
      [
        {
          name: 'snet-container-apps'
          properties: {
            addressPrefix: containerAppsSubnetPrefix
            delegations: [
              {
                name: 'Microsoft.App.environments'
                properties: {
                  serviceName: 'Microsoft.App/environments'
                }
              }
            ]
          }
        }
      ],
      postgresPrivateAccess
        ? [
            {
              name: 'snet-postgres'
              properties: {
                addressPrefix: postgresSubnetPrefix
                delegations: [
                  {
                    name: 'Microsoft.DBforPostgreSQL.flexibleServers'
                    properties: {
                      serviceName: 'Microsoft.DBforPostgreSQL/flexibleServers'
                    }
                  }
                ]
              }
            }
          ]
        : []
    )
  }
}

// Zonenavnet skal ende på .postgres.database.azure.com (ikke privatelink.*) ved VNet-integration.
resource postgresDnsZone 'Microsoft.Network/privateDnsZones@2024-06-01' = if (postgresPrivateAccess) {
  name: '${baseName}.private.postgres.database.azure.com'
  location: 'global'
  tags: tags
}

resource postgresDnsLink 'Microsoft.Network/privateDnsZones/virtualNetworkLinks@2024-06-01' = if (postgresPrivateAccess) {
  parent: postgresDnsZone
  name: 'link-${vnet.name}'
  location: 'global'
  tags: tags
  properties: {
    registrationEnabled: false
    virtualNetwork: {
      id: vnet.id
    }
  }
}

output containerAppsSubnetId string = resourceId('Microsoft.Network/virtualNetworks/subnets', vnet.name, 'snet-container-apps')
output postgresSubnetId string = postgresPrivateAccess
  ? resourceId('Microsoft.Network/virtualNetworks/subnets', vnet.name, 'snet-postgres')
  : ''
output postgresPrivateDnsZoneId string = postgresPrivateAccess ? postgresDnsZone.id : ''
output postgresDnsLinkId string = postgresPrivateAccess ? postgresDnsLink.id : ''
