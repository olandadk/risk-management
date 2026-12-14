// test – ingen secrets. Images og administratorpassword leveres ved deploy (se ../README.md).
using '../main.bicep'

// Entra (IAM-015): én multi-tenant app-registrering for SPA og API. Alle tre værdier afledes af
// RISK_ENTRA_CLIENT_ID, som release.yml sætter fra vars.ENTRA_CLIENT_ID (deploy.sh læser denne fil).
// v2.0-access tokens har `aud` = API'ets client ID (backend validerer issuer .../{tid}/v2.0), og en
// multi-tenant app skal bruge identifier URI'en api://<client-id>. Den all-zero standard giver
// login, der fejler; brug den kun til build/lint uden Azure.
var entraAppClientId = readEnvironmentVariable('RISK_ENTRA_CLIENT_ID', '00000000-0000-0000-0000-000000000000')
param entraAudience = entraAppClientId
param entraApiScope = 'api://${entraAppClientId}/access_as_user'

param environmentName = 'test'
param acrName = readEnvironmentVariable('RISK_ACR_NAME', 'riskmvpacr')
param acrResourceGroup = readEnvironmentVariable('RISK_ACR_RESOURCE_GROUP', 'rg-risk-shared')

// Digest-referencer sættes af release-workflowet (-p backendImage=... frontendImage=...).
param backendImage = readEnvironmentVariable('RISK_BACKEND_IMAGE', '')
param frontendImage = readEnvironmentVariable('RISK_FRONTEND_IMAGE', '')
param postgresAdministratorPassword = readEnvironmentVariable('RISK_POSTGRES_ADMIN_PASSWORD', '')

param vnetAddressPrefix = '10.41.0.0/16'
param containerAppsSubnetPrefix = '10.41.0.0/23'
param postgresSubnetPrefix = '10.41.2.0/26'
param containerAppsZoneRedundant = false
param logRetentionInDays = 30

param keyVaultPurgeProtection = false
param keyVaultSoftDeleteRetentionInDays = 30

param postgresSkuName = 'Standard_B2s'
param postgresSkuTier = 'Burstable'
param postgresStorageSizeGB = 32
param postgresBackupRetentionDays = 14
param postgresGeoRedundantBackup = false
param postgresHighAvailability = false
param postgresPrivateAccess = true

param entraAllowedTenantIds = []
param corsAllowedOrigins = []
param logLevel = 'INFO'
param backendCpu = '1.0'
param backendMemory = '2Gi'
param backendMinReplicas = 1
param backendMaxReplicas = 2
param backendConcurrentRequests = 20

param entraClientId = entraAppClientId
param entraAuthority = 'https://login.microsoftonline.com/organizations'
param cspConnectExtra = ''
param frontendMinReplicas = 1
param frontendMaxReplicas = 2
