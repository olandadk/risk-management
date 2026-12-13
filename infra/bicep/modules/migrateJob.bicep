// Container Apps Job »migrate« (manuel trigger): kører `alembic -c alembic.ini upgrade head` med backend-imaget.
// Forbindelsen bruger den privilegerede migrationsrolle (Key Vault-secret risk-migration-database-url).
// Bemærk F2-02: 02b kræver CREATEROLE og tildeling af BYPASSRLS (risk_identity_definer); skal verificeres
// på Flexible Server i dev (se docs/operations/runbook.md).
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
param replicaTimeoutSeconds int = 1800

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
      // Ingen automatisk genkørsel: en fejlet migration skal undersøges (Alembic kører i én transaktion pr. revision).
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
          name: 'risk-migration-database-url'
          keyVaultUrl: '${keyVaultUri}secrets/risk-migration-database-url'
          identity: identityId
        }
      ]
    }
    template: {
      containers: [
        {
          name: 'migrate'
          image: image
          command: [
            'alembic'
          ]
          args: [
            '-c'
            'alembic.ini'
            'upgrade'
            'head'
          ]
          resources: {
            cpu: json('0.5')
            memory: '1Gi'
          }
          env: [
            {
              name: 'RISK_MIGRATION_DATABASE_URL'
              secretRef: 'risk-migration-database-url'
            }
          ]
        }
      ]
    }
  }
}

output name string = job.name
