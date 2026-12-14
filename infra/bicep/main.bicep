// Risk Management MVP – Azure-infrastruktur pr. miljø (06 §3.1 og Fase 12; 03 »Security and operations«).
// Scope: resource group (én resource group pr. miljø: dev, test, prod).
//
// Deploy (se README.md):
//   az deployment group create -g <rg> -f infra/bicep/main.bicep -p infra/bicep/env/<env>.bicepparam \
//     -p backendImage=<acr>.azurecr.io/risk-backend@sha256:... frontendImage=<acr>.azurecr.io/risk-frontend@sha256:...
//
// Ingen secrets i parameterfiler: databaseforbindelser ligger i Key Vault og læses af Container Apps via
// den user-assigned managed identity. PostgreSQL-administratorpasswordet leveres ved deploy (miljøvariabel).
targetScope = 'resourceGroup'

// ---------------------------------------------------------------------------------------------------------
// Generelt
// ---------------------------------------------------------------------------------------------------------
@description('Miljø. Styrer navngivning og RISK_ENVIRONMENT i backend.')
@allowed([
  'dev'
  'test'
  'prod'
])
param environmentName string

@description('Azure-region.')
param location string = resourceGroup().location

@description('Navnepræfiks for ressourcer.')
@minLength(2)
@maxLength(10)
param namePrefix string = 'risk'

@description('Ekstra tags.')
param extraTags object = {}

@description('Opret/opdatér backend- og frontend-Container Apps. false ved bootstrap (før Key Vault-secrets findes) og i release-workflowets migrationstrin.')
param deployApps bool = true

@description('Opret/opdatér migrationsjobbet. false ved bootstrap (før Key Vault-secret risk-migration-database-url findes).')
param deployMigrationJob bool = true

@description('Opret/opdatér provisioneringsjobbet (ONB-007, Fase 12b). Kræver Key Vault-secrets risk-database-url og risk-identity-resolver-database-url; følger derfor deployApps som standard.')
param deployProvisionJob bool = deployApps

// ---------------------------------------------------------------------------------------------------------
// Images (samme digest promoveres dev → test → prod; 06 Gate F)
// ---------------------------------------------------------------------------------------------------------
@description('Backend-image som digest-reference: <acr>.azurecr.io/risk-backend@sha256:<digest>. Tags afvises.')
param backendImage string

@description('Frontend-image som digest-reference: <acr>.azurecr.io/risk-frontend@sha256:<digest>. Tags afvises.')
param frontendImage string

@description('Navn på eksisterende Azure Container Registry.')
param acrName string

@description('Resource group for den eksisterende ACR.')
param acrResourceGroup string

// ---------------------------------------------------------------------------------------------------------
// Netværk
// ---------------------------------------------------------------------------------------------------------
param vnetAddressPrefix string = '10.40.0.0/16'
param containerAppsSubnetPrefix string = '10.40.0.0/23'
param postgresSubnetPrefix string = '10.40.2.0/26'

@description('Zone redundancy for Container Apps-miljøet.')
param containerAppsZoneRedundant bool = false

// ---------------------------------------------------------------------------------------------------------
// Observability
// ---------------------------------------------------------------------------------------------------------
@minValue(30)
@maxValue(730)
param logRetentionInDays int = 30

// ---------------------------------------------------------------------------------------------------------
// Key Vault
// ---------------------------------------------------------------------------------------------------------
@description('Purge protection på Key Vault (true i prod; kan ikke slås fra igen).')
param keyVaultPurgeProtection bool = false

@minValue(7)
@maxValue(90)
param keyVaultSoftDeleteRetentionInDays int = 90

// ---------------------------------------------------------------------------------------------------------
// PostgreSQL
// ---------------------------------------------------------------------------------------------------------
param postgresAdministratorLogin string = 'riskadmin'

@description('PostgreSQL-administratorpassword. Sæt via miljøvariabel RISK_POSTGRES_ADMIN_PASSWORD i .bicepparam (aldrig i fil).')
@secure()
param postgresAdministratorPassword string

param postgresSkuName string = 'Standard_B1ms'

@allowed([
  'Burstable'
  'GeneralPurpose'
  'MemoryOptimized'
])
param postgresSkuTier string = 'Burstable'

@minValue(32)
param postgresStorageSizeGB int = 32

@minValue(7)
@maxValue(35)
param postgresBackupRetentionDays int = 7

param postgresGeoRedundantBackup bool = false
param postgresHighAvailability bool = false

@description('Private access (VNet-integration). false = offentlig adgang begrænset af postgresFirewallRules.')
param postgresPrivateAccess bool = true

@description('Firewallregler ved offentlig adgang: [{ name, startIpAddress, endIpAddress }].')
param postgresFirewallRules array = []

// ---------------------------------------------------------------------------------------------------------
// Backend (FastAPI)
// ---------------------------------------------------------------------------------------------------------
@description('Entra API-audience = API\'ets client ID (v2.0-access tokens har aud = client ID). Afledes af RISK_ENTRA_CLIENT_ID i .bicepparam.')
param entraAudience string

@description('Valgfri allowlist af Entra-tenant-ID\'er (dedikeret installation). Tom = alle tenants med aktiv profil.')
param entraAllowedTenantIds array = []

@description('CORS-allowlist (normalt tom: SPA kalder same-origin via frontend-proxy).')
param corsAllowedOrigins array = []

@allowed([
  'DEBUG'
  'INFO'
  'WARNING'
  'ERROR'
])
param logLevel string = 'INFO'

param backendCpu string = '1.0'
param backendMemory string = '2Gi'
param backendMinReplicas int = 1
param backendMaxReplicas int = 2
param backendConcurrentRequests int = 20

// ---------------------------------------------------------------------------------------------------------
// Frontend (nginx + SPA)
// ---------------------------------------------------------------------------------------------------------
@description('Entra-app-registreringens client ID (SPA).')
param entraClientId string

@description('Entra-authority, fx https://login.microsoftonline.com/organizations.')
param entraAuthority string

@description('Delegeret API-scope: api://<client-id>/access_as_user. Afledes af RISK_ENTRA_CLIENT_ID i .bicepparam.')
param entraApiScope string

@description('Entra-login-origin til frontendens CSP.')
param entraLoginOrigin string = replace(environment().authentication.loginEndpoint, '.com/', '.com')

@description('Ekstra CSP connect-src-kilder (valgfri).')
param cspConnectExtra string = ''

param frontendCpu string = '0.5'
param frontendMemory string = '1Gi'
param frontendMinReplicas int = 1
param frontendMaxReplicas int = 2

@description('Valgfrit custom domain til frontend (tom = standard-FQDN).')
param customDomainName string = ''

@description('Certifikat-resource-ID i Container Apps-miljøet til custom domain.')
param customDomainCertificateId string = ''

// ---------------------------------------------------------------------------------------------------------
// Validering (fejler deployment før ressourcer ændres)
// ---------------------------------------------------------------------------------------------------------
var digestMarker = '@sha256:'
var validatedBackendImage = contains(backendImage, digestMarker)
  ? backendImage
  : fail('backendImage skal være en digest-reference (<acr>.azurecr.io/risk-backend@sha256:...), ikke et tag.')
var validatedFrontendImage = contains(frontendImage, digestMarker)
  ? frontendImage
  : fail('frontendImage skal være en digest-reference (<acr>.azurecr.io/risk-frontend@sha256:...), ikke et tag.')
var validatedAdminPassword = !empty(postgresAdministratorPassword)
  ? postgresAdministratorPassword
  : fail('postgresAdministratorPassword mangler (sæt RISK_POSTGRES_ADMIN_PASSWORD).')
var validatedCustomDomainCertificateId = empty(customDomainName) || !empty(customDomainCertificateId)
  ? customDomainCertificateId
  : fail('customDomainCertificateId kræves, når customDomainName er sat.')

var baseName = '${namePrefix}-${environmentName}'
var tags = union(
  {
    application: 'risk-management-mvp'
    environment: environmentName
  },
  extraTags
)
var keyVaultName = take('kv-${namePrefix}${environmentName}-${uniqueString(resourceGroup().id)}', 24)

// ---------------------------------------------------------------------------------------------------------
// Moduler
// ---------------------------------------------------------------------------------------------------------
module monitoring 'modules/monitoring.bicep' = {
  name: 'monitoring'
  params: {
    location: location
    baseName: baseName
    retentionInDays: logRetentionInDays
    tags: tags
  }
}

module identity 'modules/identity.bicep' = {
  name: 'identity'
  params: {
    location: location
    baseName: baseName
    tags: tags
  }
}

module network 'modules/network.bicep' = {
  name: 'network'
  params: {
    location: location
    baseName: baseName
    tags: tags
    addressPrefix: vnetAddressPrefix
    containerAppsSubnetPrefix: containerAppsSubnetPrefix
    postgresSubnetPrefix: postgresSubnetPrefix
    postgresPrivateAccess: postgresPrivateAccess
  }
}

module keyVault 'modules/keyvault.bicep' = {
  name: 'keyvault'
  params: {
    location: location
    name: keyVaultName
    tags: tags
    enablePurgeProtection: keyVaultPurgeProtection
    softDeleteRetentionInDays: keyVaultSoftDeleteRetentionInDays
    readerPrincipalId: identity.outputs.principalId
  }
}

module acrPull 'modules/acrPull.bicep' = {
  name: 'acr-pull-${environmentName}'
  scope: resourceGroup(acrResourceGroup)
  params: {
    registryName: acrName
    principalId: identity.outputs.principalId
  }
}

module postgres 'modules/postgres.bicep' = {
  name: 'postgres'
  params: {
    location: location
    baseName: baseName
    tags: tags
    administratorLogin: postgresAdministratorLogin
    administratorPassword: validatedAdminPassword
    skuName: postgresSkuName
    skuTier: postgresSkuTier
    storageSizeGB: postgresStorageSizeGB
    backupRetentionDays: postgresBackupRetentionDays
    geoRedundantBackup: postgresGeoRedundantBackup
    highAvailability: postgresHighAvailability
    privateAccess: postgresPrivateAccess
    delegatedSubnetId: network.outputs.postgresSubnetId
    privateDnsZoneId: network.outputs.postgresPrivateDnsZoneId
    firewallRules: postgresFirewallRules
    databaseName: 'risk_mvp'
  }
}

module containerAppsEnvironment 'modules/containerAppsEnvironment.bicep' = {
  name: 'container-apps-environment'
  params: {
    location: location
    baseName: baseName
    tags: tags
    logAnalyticsWorkspaceName: monitoring.outputs.workspaceName
    infrastructureSubnetId: network.outputs.containerAppsSubnetId
    zoneRedundant: containerAppsZoneRedundant
  }
}

module migrateJob 'modules/migrateJob.bicep' = if (deployMigrationJob) {
  name: 'migrate-job'
  params: {
    location: location
    tags: tags
    name: 'job-${baseName}-migrate'
    environmentId: containerAppsEnvironment.outputs.id
    image: validatedBackendImage
    registryServer: acrPull.outputs.loginServer
    identityId: identity.outputs.id
    keyVaultUri: keyVault.outputs.uri
  }
  dependsOn: [
    postgres
  ]
}

module provisionJob 'modules/provisionJob.bicep' = if (deployProvisionJob) {
  name: 'provision-job'
  params: {
    location: location
    tags: tags
    name: 'job-${baseName}-provision'
    environmentId: containerAppsEnvironment.outputs.id
    image: validatedBackendImage
    registryServer: acrPull.outputs.loginServer
    identityId: identity.outputs.id
    keyVaultUri: keyVault.outputs.uri
  }
  dependsOn: [
    postgres
  ]
}

module backend 'modules/backendApp.bicep' = if (deployApps) {
  name: 'backend-app'
  params: {
    location: location
    tags: tags
    name: 'ca-${baseName}-backend'
    environmentId: containerAppsEnvironment.outputs.id
    image: validatedBackendImage
    registryServer: acrPull.outputs.loginServer
    identityId: identity.outputs.id
    keyVaultUri: keyVault.outputs.uri
    appInsightsName: monitoring.outputs.appInsightsName
    environmentName: environmentName
    entraAudience: entraAudience
    entraAllowedTenantIds: entraAllowedTenantIds
    corsAllowedOrigins: corsAllowedOrigins
    logLevel: logLevel
    cpu: backendCpu
    memory: backendMemory
    minReplicas: backendMinReplicas
    maxReplicas: backendMaxReplicas
    concurrentRequests: backendConcurrentRequests
  }
  dependsOn: [
    postgres
  ]
}

module frontend 'modules/frontendApp.bicep' = if (deployApps) {
  name: 'frontend-app'
  params: {
    location: location
    tags: tags
    name: 'ca-${baseName}-frontend'
    environmentId: containerAppsEnvironment.outputs.id
    image: validatedFrontendImage
    registryServer: acrPull.outputs.loginServer
    identityId: identity.outputs.id
    apiUpstream: 'https://${backend!.outputs.internalFqdn}'
    entraClientId: entraClientId
    entraAuthority: entraAuthority
    entraApiScope: entraApiScope
    entraLoginOrigin: entraLoginOrigin
    cspConnectExtra: cspConnectExtra
    cpu: frontendCpu
    memory: frontendMemory
    minReplicas: frontendMinReplicas
    maxReplicas: frontendMaxReplicas
    customDomainName: customDomainName
    customDomainCertificateId: validatedCustomDomainCertificateId
  }
}

// ---------------------------------------------------------------------------------------------------------
// Outputs
// ---------------------------------------------------------------------------------------------------------
output frontendFqdn string = deployApps ? frontend!.outputs.fqdn : ''
output backendInternalFqdn string = deployApps ? backend!.outputs.internalFqdn : ''
output backendAppName string = deployApps ? backend!.outputs.name : ''
output frontendAppName string = deployApps ? frontend!.outputs.name : ''
output keyVaultName string = keyVault.outputs.name
output identityClientId string = identity.outputs.clientId
output migrateJobName string = deployMigrationJob ? migrateJob!.outputs.name : ''
output provisionJobName string = deployProvisionJob ? provisionJob!.outputs.name : ''
output containerAppsEnvironmentName string = containerAppsEnvironment.outputs.name
output postgresServerFqdn string = postgres.outputs.fqdn
output appInsightsName string = monitoring.outputs.appInsightsName
