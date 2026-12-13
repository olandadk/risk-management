// Container App »frontend« (nginx + SPA). Ekstern ingress; /api/ proxies til backendens interne FQDN.
// Entra-konfiguration leveres som runtime-miljøvariabler, så samme image-digest kan promoveres.
param location string
param tags object

param name string
param environmentId string

@description('Frontend-image som digest-reference (<acr>.azurecr.io/risk-frontend@sha256:...). Valideres i main.bicep.')
param image string

param registryServer string
param identityId string

@description('Backend-upstream (https://<backend intern FQDN>).')
param apiUpstream string

param entraClientId string
param entraAuthority string
param entraApiScope string

@description('Entra-login-origin til CSP (connect-src/frame-src), fx https://login.microsoftonline.com.')
param entraLoginOrigin string

@description('Ekstra CSP connect-src-kilder (valgfri, mellemrumssepareret).')
param cspConnectExtra string

param cpu string
param memory string

@minValue(0)
param minReplicas int
@minValue(1)
param maxReplicas int

@description('Valgfrit custom domain (tom = kun standard-FQDN).')
param customDomainName string

@description('Resource-ID for certifikat i Container Apps-miljøet (kræves ved custom domain).')
param customDomainCertificateId string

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
        external: true
        targetPort: 8080
        transport: 'auto'
        allowInsecure: false
        customDomains: empty(customDomainName)
          ? []
          : [
              {
                name: customDomainName
                certificateId: customDomainCertificateId
                bindingType: 'SniEnabled'
              }
            ]
      }
      registries: [
        {
          server: registryServer
          identity: identityId
        }
      ]
    }
    template: {
      containers: [
        {
          name: 'frontend'
          image: image
          resources: {
            cpu: json(cpu)
            memory: memory
          }
          env: [
            {
              name: 'RISK_API_UPSTREAM'
              value: apiUpstream
            }
            {
              name: 'RISK_ENTRA_CLIENT_ID'
              value: entraClientId
            }
            {
              name: 'RISK_ENTRA_AUTHORITY'
              value: entraAuthority
            }
            {
              name: 'RISK_ENTRA_API_SCOPE'
              value: entraApiScope
            }
            {
              name: 'RISK_ENTRA_LOGIN_ORIGIN'
              value: entraLoginOrigin
            }
            {
              name: 'RISK_CSP_CONNECT_EXTRA'
              value: cspConnectExtra
            }
          ]
          probes: [
            {
              type: 'Liveness'
              httpGet: {
                path: '/healthz'
                port: 8080
              }
              periodSeconds: 30
            }
            {
              type: 'Readiness'
              httpGet: {
                path: '/healthz'
                port: 8080
              }
              periodSeconds: 10
            }
          ]
        }
      ]
      scale: {
        minReplicas: minReplicas
        maxReplicas: maxReplicas
      }
    }
  }
}

output name string = app.name
output fqdn string = app.properties.configuration.ingress.fqdn
