// Container Apps Job »provision« (manuel trigger): leverandørstyret tenantprovisionering (ONB-007, Fase 12b,
// CR-2026-12-14-onb007-tenant-provisioning). Kører `python -m app.provisioning provision-tenant` med
// backend-imaget (samme digest som backend-appen).
//
// Ingen HTTP-flade. Forbindelserne bruger runtime-rollen (risk-database-url, medlem af risk_app, under
// FORCE RLS) og resolver-rollen (risk-identity-resolver-database-url, kun EXECUTE på identitetsfunktionerne)
// – aldrig migrations- eller administratorrollen. Inputværdier sættes pr. kørsel som RISK_PROVISION_*-
// miljøvariabler (se docs/operations/runbook.md §3.4) og fjernes igen efter kørslen.
param location string
param tags object

param name string
param environmentId string

@description('Backend-image som digest-reference (samme digest som backend-appen).')
param image string

param registryServer string
param identityId string
param keyVaultUri string

@minValue(60)
param replicaTimeoutSeconds int = 300

resource job 'Microsoft.App/jobs@2024-03-01' = {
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
      triggerType: 'Manual'
      replicaTimeout: replicaTimeoutSeconds
      // Ingen automatisk genkørsel: kommandoen er idempotent, men et resultat skal læses af operatøren.
      replicaRetryLimit: 0
      manualTriggerConfig: {
        parallelism: 1
        replicaCompletionCount: 1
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
      ]
    }
    template: {
      containers: [
        {
          name: 'provision'
          image: image
          command: [
            'python'
          ]
          args: [
            '-m'
            'app.provisioning'
            'provision-tenant'
          ]
          resources: {
            cpu: json('0.25')
            memory: '0.5Gi'
          }
          env: [
            {
              name: 'RISK_DATABASE_URL'
              secretRef: 'risk-database-url'
            }
            {
              name: 'RISK_IDENTITY_RESOLVER_DATABASE_URL'
              secretRef: 'risk-identity-resolver-database-url'
            }
          ]
        }
      ]
    }
  }
}

output name string = job.name
