// Container App »backend« (FastAPI). Kun intern ingress – frontend (nginx) proxier /api/ hertil.
// Secrets er Key Vault-referencer via den user-assigned managed identity (ingen secretværdier i Bicep).
param location string
param tags object

param name string
param environmentId string

@description('Backend-image som digest-reference (<acr>.azurecr.io/risk-backend@sha256:...). Valideres i main.bicep.')
param image string

param registryServer string
param identityId string
param keyVaultUri string

@description('Application Insights-komponent i samme resource group; connection string sættes som secretRef.')
param appInsightsName string

@allowed([
  'dev'
  'test'
  'prod'
])
param environmentName string

param entraAudience string
param entraAllowedTenantIds array
param corsAllowedOrigins array

@allowed([
  'DEBUG'
  'INFO'
  'WARNING'
  'ERROR'
])
param logLevel string

@description('vCPU pr. replika (string, fx \'1.0\'). Dimensioneret til synkron PDF-rendering i Chromium.')
param cpu string
param memory string

@minValue(0)
param minReplicas int
@minValue(1)
param maxReplicas int

@description('Samtidige HTTP-requests pr. replika før skalering.')
param concurrentRequests int

resource appInsights 'Microsoft.Insights/components@2020-02-02' existing = {
  name: appInsightsName
}

resource app 'Microsoft.App/containerApps@2024-03-01' = {
  name: name
  location: location
  tags: tags
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${identityId}': {}
    }
  }
  properties: {
    environmentId: environmentId
    workloadProfileName: 'Consumption'
    configuration: {
      activeRevisionsMode: 'Single'
      ingress: {
        external: false
        targetPort: 8000
        transport: 'auto'
        allowInsecure: false
      }
      registries: [
        {
          server: registryServer
          identity: identityId
        }
      ]
      secrets: [
        {
          name: 'risk-database-url'
          keyVaultUrl: '${keyVaultUri}secrets/risk-database-url'
          identity: identityId
        }
        {
          name: 'risk-identity-resolver-database-url'
          keyVaultUrl: '${keyVaultUri}secrets/risk-identity-resolver-database-url'
          identity: identityId
        }
        {
          name: 'applicationinsights-connection-string'
          value: appInsights.properties.ConnectionString
        }
      ]
    }
    template: {
      containers: [
        {
          name: 'backend'
          image: image
          resources: {
            cpu: json(cpu)
            memory: memory
          }
          env: [
            {
              name: 'RISK_ENVIRONMENT'
              value: environmentName
            }
            {
              name: 'RISK_LOG_LEVEL'
              value: logLevel
            }
            {
              name: 'RISK_ENTRA_AUDIENCE'
              value: entraAudience
            }
            {
              name: 'RISK_ENTRA_ALLOWED_TENANT_IDS'
              value: string(entraAllowedTenantIds)
            }
            {
              name: 'RISK_CORS_ALLOWED_ORIGINS'
              value: string(corsAllowedOrigins)
            }
            {
              name: 'RISK_DATABASE_URL'
              secretRef: 'risk-database-url'
            }
            {
              name: 'RISK_IDENTITY_RESOLVER_DATABASE_URL'
              secretRef: 'risk-identity-resolver-database-url'
            }
            {
              name: 'APPLICATIONINSIGHTS_CONNECTION_STRING'
              secretRef: 'applicationinsights-connection-string'
            }
          ]
          probes: [
            {
              type: 'Liveness'
              httpGet: {
                path: '/api/v1/health/live'
                port: 8000
              }
              initialDelaySeconds: 10
              periodSeconds: 15
              timeoutSeconds: 5
              failureThreshold: 3
            }
            {
              type: 'Readiness'
              httpGet: {
                path: '/api/v1/health/ready'
                port: 8000
              }
              initialDelaySeconds: 5
              periodSeconds: 10
              timeoutSeconds: 5
              failureThreshold: 3
            }
          ]
        }
      ]
      scale: {
        minReplicas: minReplicas
        maxReplicas: maxReplicas
        rules: [
          {
            name: 'http'
            http: {
              metadata: {
                concurrentRequests: string(concurrentRequests)
              }
            }
          }
        ]
      }
    }
  }
}

output name string = app.name
output internalFqdn string = app.properties.configuration.ingress.fqdn
