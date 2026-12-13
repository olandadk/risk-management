#!/usr/bin/env bash
# Deploy af ét miljø med FASTE image-digests (06 Gate F »Samme image digest promoveres mellem miljøer«).
# Bruges af .github/workflows/release.yml (dev → test → prod) og kan køres manuelt efter `az login`.
#
#   infra/bicep/deploy.sh <dev|test|prod> <resource-group> <backend-image@sha256:…> <frontend-image@sha256:…>
#
# Forløb:
#   1. Validerer, at begge images er digest-referencer (ingen tags).
#   2. Henter PostgreSQL-administratorpassword fra miljøets Key Vault (secret postgres-admin-password).
#   3. Deploy uden apps (deployApps=false): infrastruktur + migrationsjob med det nye backend-digest.
#      Kørende app-revisioner berøres ikke (incremental mode).
#   4. Starter Container Apps Job »migrate« (alembic upgrade head) og venter på Succeeded.
#   5. Fuld deploy (deployApps=true): backend og frontend skifter til de nye digests (Single revision mode;
#      ny revision får først trafik, når readiness-proben er grøn).
#   6. Kontrollerer, at apps kører de forventede digests, og smoke-tester /healthz (nginx) og /api/v1/health/ready (via frontend-proxy).
#
# Miljøvariabler (valgfri): RISK_ACR_NAME, RISK_ACR_RESOURCE_GROUP, RISK_ENTRA_CLIENT_ID (læses af .bicepparam),
# RISK_MIGRATION_TIMEOUT_SECONDS (standard 1800).
set -euo pipefail

ENV_NAME="${1:?miljø (dev|test|prod) mangler}"
RG="${2:?resource group mangler}"
BACKEND_IMAGE="${3:?backend-image mangler}"
FRONTEND_IMAGE="${4:?frontend-image mangler}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MIGRATION_TIMEOUT="${RISK_MIGRATION_TIMEOUT_SECONDS:-1800}"

case "$ENV_NAME" in dev | test | prod) ;; *) echo "Ukendt miljø: $ENV_NAME" >&2; exit 2 ;; esac

DIGEST_RE='^[a-z0-9][a-z0-9.-]*\.azurecr\.io/risk-(backend|frontend)@sha256:[a-f0-9]{64}$'
for image in "$BACKEND_IMAGE" "$FRONTEND_IMAGE"; do
  if [[ ! "$image" =~ $DIGEST_RE ]]; then
    echo "Image er ikke en digest-reference fra ACR: $image" >&2
    exit 2
  fi
done
[[ "$BACKEND_IMAGE" == *"/risk-backend@"* && "$FRONTEND_IMAGE" == *"/risk-frontend@"* ]] ||
  { echo "Backend/frontend-images er byttet om." >&2; exit 2; }

export RISK_BACKEND_IMAGE="$BACKEND_IMAGE" RISK_FRONTEND_IMAGE="$FRONTEND_IMAGE"
PARAMS="$HERE/env/$ENV_NAME.bicepparam"

echo "== Key Vault og administratorpassword ($ENV_NAME)"
VAULT="$(az keyvault list -g "$RG" --query "[?tags.application=='risk-management-mvp'] | [0].name" -o tsv)"
[[ -n "$VAULT" ]] || { echo "Ingen Key Vault i $RG – kør bootstrap (README)." >&2; exit 1; }
RISK_POSTGRES_ADMIN_PASSWORD="$(az keyvault secret show --vault-name "$VAULT" --name postgres-admin-password --query value -o tsv)"
[[ -n "${GITHUB_ACTIONS:-}" ]] && echo "::add-mask::$RISK_POSTGRES_ADMIN_PASSWORD"
export RISK_POSTGRES_ADMIN_PASSWORD

deploy() { # deploy <navn> <deployApps>
  az deployment group create -g "$RG" -n "$1" \
    -f "$HERE/main.bicep" -p "$PARAMS" -p deployApps="$2" deployMigrationJob=true \
    --query properties.outputs -o json
}

STAMP="$(date -u +%Y%m%d%H%M%S)"
echo "== 1/3 Infrastruktur + migrationsjob (apps uændrede)"
OUTPUTS="$(deploy "risk-$ENV_NAME-infra-$STAMP" false)"
JOB="$(jq -r '.migrateJobName.value' <<<"$OUTPUTS")"

echo "== 2/3 Migration: $JOB"
EXECUTION="$(az containerapp job start -g "$RG" -n "$JOB" --query name -o tsv)"
deadline=$(($(date +%s) + MIGRATION_TIMEOUT))
while :; do
  STATUS="$(az containerapp job execution show -g "$RG" -n "$JOB" --job-execution-name "$EXECUTION" \
    --query properties.status -o tsv)"
  echo "  $EXECUTION: $STATUS"
  case "$STATUS" in
    Succeeded) break ;;
    Failed | Stopped | Degraded)
      echo "Migration fejlede – apps er IKKE opdateret. Se logs i Log Analytics (ContainerAppConsoleLogs_CL, $JOB)." >&2
      exit 1 ;;
  esac
  (($(date +%s) < deadline)) || { echo "Timeout på migration." >&2; exit 1; }
  sleep 15
done

echo "== 3/3 Apps → nye digests"
OUTPUTS="$(deploy "risk-$ENV_NAME-apps-$STAMP" true)"
FRONTEND_FQDN="$(jq -r '.frontendFqdn.value' <<<"$OUTPUTS")"
BACKEND_APP="$(jq -r '.backendAppName.value' <<<"$OUTPUTS")"
FRONTEND_APP="$(jq -r '.frontendAppName.value' <<<"$OUTPUTS")"

for pair in "$BACKEND_APP=$BACKEND_IMAGE" "$FRONTEND_APP=$FRONTEND_IMAGE"; do
  app="${pair%%=*}"; expected="${pair#*=}"
  actual="$(az containerapp show -g "$RG" -n "$app" --query 'properties.template.containers[0].image' -o tsv)"
  [[ "$actual" == "$expected" ]] || { echo "$app kører $actual, forventet $expected" >&2; exit 1; }
  echo "  $app: $actual"
done

for path in /healthz /api/v1/health/ready; do
  echo "== Smoke test: https://$FRONTEND_FQDN$path"
  curl -fsS -o /dev/null --retry 20 --retry-delay 15 --retry-all-errors --max-time 20 \
    "https://$FRONTEND_FQDN$path"
  echo "  OK"
done

if [[ -n "${GITHUB_OUTPUT:-}" ]]; then
  echo "frontend-url=https://$FRONTEND_FQDN" >>"$GITHUB_OUTPUT"
fi
