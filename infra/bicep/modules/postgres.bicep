// Azure Database for PostgreSQL Flexible Server 16 (02: PostgreSQL 15+), database `risk_mvp`.
// PITR via backupRetentionDays/geoRedundantBackup pr. miljø (01 §23.5; RPO/RTO fastsættes pr. installation).
param location string
param baseName string
param tags object

@description('Administratorlogin (bootstrap/drift; ikke runtime). Applikationsroller oprettes af migration 0002 (02b).')
param administratorLogin string

@description('Administratorpassword. Leveres ved deploy (fx fra Key Vault-secret postgres-admin-password) – aldrig i parameterfiler.')
@secure()
param administratorPassword string

@description('Compute-SKU, fx Standard_B1ms (Burstable) eller Standard_D2ds_v5 (GeneralPurpose).')
param skuName string

@allowed([
  'Burstable'
  'GeneralPurpose'
  'MemoryOptimized'
])
param skuTier string

@minValue(32)
param storageSizeGB int

@description('PITR-retention (7–35 dage).')
@minValue(7)
@maxValue(35)
param backupRetentionDays int

@description('Geo-redundant backup (kan kun vælges ved oprettelse af serveren).')
param geoRedundantBackup bool

@description('Zone-redundant high availability (ikke understøttet på Burstable).')
param highAvailability bool

@description('Private access via delegeret subnet (anbefalet). false = offentlig adgang med firewallregler.')
param privateAccess bool

@description('Delegeret subnet-ID (kun private access).')
param delegatedSubnetId string

@description('Privat DNS-zone-ID (kun private access).')
param privateDnsZoneId string

@description('Firewallregler ved offentlig adgang: [{ name, startIpAddress, endIpAddress }].')
param firewallRules array

@description('Databasenavn.')
param databaseName string

resource server 'Microsoft.DBforPostgreSQL/flexibleServers@2024-08-01' = {
  name: 'psql-${baseName}-${uniqueString(resourceGroup().id)}'
  location: location
  tags: tags
  sku: {
    name: skuName
    tier: skuTier
  }
  properties: {
    version: '16'
    administratorLogin: administratorLogin
    administratorLoginPassword: administratorPassword
    authConfig: {
      // Password-login bruges af applikationens LOGIN-roller (connection strings i Key Vault).
      passwordAuth: 'Enabled'
      activeDirectoryAuth: 'Enabled'
      tenantId: subscription().tenantId
    }
    storage: {
      storageSizeGB: storageSizeGB
      autoGrow: 'Enabled'
    }
    backup: {
      backupRetentionDays: backupRetentionDays
      geoRedundantBackup: geoRedundantBackup ? 'Enabled' : 'Disabled'
    }
    highAvailability: {
      mode: highAvailability ? 'ZoneRedundant' : 'Disabled'
    }
    network: privateAccess
      ? {
          delegatedSubnetResourceId: delegatedSubnetId
          privateDnsZoneArmResourceId: privateDnsZoneId
          publicNetworkAccess: 'Disabled'
        }
      : {
          publicNetworkAccess: 'Enabled'
        }
  }
}

// TLS håndhæves for alle forbindelser.
resource requireTls 'Microsoft.DBforPostgreSQL/flexibleServers/configurations@2024-08-01' = {
  parent: server
  name: 'require_secure_transport'
  properties: {
    value: 'on'
    source: 'user-override'
  }
}

resource minTls 'Microsoft.DBforPostgreSQL/flexibleServers/configurations@2024-08-01' = {
  parent: server
  name: 'ssl_min_protocol_version'
  properties: {
    value: 'TLSv1.2'
    source: 'user-override'
  }
  dependsOn: [
    requireTls
  ]
}

// 02 kræver pgcrypto (CREATE EXTENSION IF NOT EXISTS pgcrypto); Flexible Server kræver allowlisting.
resource extensions 'Microsoft.DBforPostgreSQL/flexibleServers/configurations@2024-08-01' = {
  parent: server
  name: 'azure.extensions'
  properties: {
    value: 'PGCRYPTO'
    source: 'user-override'
  }
  dependsOn: [
    minTls
  ]
}

// Fase 12 (perf-fund): assign_assessment_version() tager én advisory lock pr. gemt vurdering i
// transaktionen. En atomisk Excel-import med op til 1.000 risici kan derfor tage ~1.000 låse;
// standarden (64 × max_connections) kan udtømmes ved samtidige maksimale imports.
resource maxLocks 'Microsoft.DBforPostgreSQL/flexibleServers/configurations@2024-08-01' = {
  parent: server
  name: 'max_locks_per_transaction'
  properties: {
    value: '256'
    source: 'user-override'
  }
  dependsOn: [
    extensions
  ]
}

resource database 'Microsoft.DBforPostgreSQL/flexibleServers/databases@2024-08-01' = {
  parent: server
  name: databaseName
  properties: {
    charset: 'UTF8'
    collation: 'en_US.utf8'
  }
  dependsOn: [
    extensions
  ]
}

resource firewall 'Microsoft.DBforPostgreSQL/flexibleServers/firewallRules@2024-08-01' = [
  for rule in (privateAccess ? [] : firewallRules): {
    parent: server
    name: rule.name
    properties: {
      startIpAddress: rule.startIpAddress
      endIpAddress: rule.endIpAddress
    }
  }
]

output serverName string = server.name
output fqdn string = server.properties.fullyQualifiedDomainName
output databaseName string = database.name
