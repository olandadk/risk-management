// prod – ingen secrets. Images og administratorpassword leveres ved deploy (se ../README.md).
using '../main.bicep'

param environmentName = 'prod'
param acrName = readEnvironmentVariable('RISK_ACR_NAME', 'riskmvpacr')
param acrResourceGroup = readEnvironmentVariable('RISK_ACR_RESOURCE_GROUP', 'rg-risk-shared')

// Digest-referencer sættes af release-workflowet (-p backendImage=... frontendImage=...).
param backendImage = readEnvironmentVariable('RISK_BACKEND_IMAGE', '')
param frontendImage = readEnvironmentVariable('RISK_FRONTEND_IMAGE', '')
param postgresAdministratorPassword = readEnvironmentVariable('RISK_POSTGRES_ADMIN_PASSWORD', '')

param vnetAddressPrefix = '10.42.0.0/16'
param containerAppsSubnetPrefix = '10.42.0.0/23'
param postgresSubnetPrefix = '10.42.2.0/26'
param containerAppsZoneRedundant = true
param logRetentionInDays = 90

param keyVaultPurgeProtection = true
param keyVaultSoftDeleteRetentionInDays = 90

// PITR: 35 dages retention og geo-redundant backup. Zone-redundant HA (kræver GeneralPurpose).
param postgresSkuName = 'Standard_D2ds_v5'
param postgresSkuTier = 'GeneralPurpose'
param postgresStorageSizeGB = 64
param postgresBackupRetentionDays = 35
param postgresGeoRedundantBackup = true
param postgresHighAvailability = true
param postgresPrivateAccess = true

param entraAudience = 'api://risk-management'
param entraAllowedTenantIds = []
param corsAllowedOrigins = []
param logLevel = 'INFO'
// Synkron PDF-rendering (Chromium) i requesten: 2 vCPU/4 GiB pr. replika.
param backendCpu = '2.0'
param backendMemory = '4Gi'
param backendMinReplicas = 2
param backendMaxReplicas = 6
param backendConcurrentRequests = 20

param entraClientId = readEnvironmentVariable('RISK_ENTRA_CLIENT_ID', '00000000-0000-0000-0000-000000000000')
param entraAuthority = 'https://login.microsoftonline.com/organizations'
param entraApiScope = 'api://risk-management/access_as_user'
param cspConnectExtra = ''
param frontendMinReplicas = 2
param frontendMaxReplicas = 4
param customDomainName = ''
param customDomainCertificateId = ''
