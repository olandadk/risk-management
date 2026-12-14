#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

usage() {
  cat << 'USAGE'
Brug:
  scripts/deploy-azure.sh <dev|test|prod> [valgmuligheder]

Valgmuligheder:
  -g, --resource-group <rg>     Azure Resource Group (standard: $AZURE_RESOURCE_GROUP eller rg-risk-<env>)
  --acr <navn>                  Azure Container Registry-navn (standard: $RISK_ACR_NAME eller riskmvpacr)
  --acr-rg <rg>                 ACR Resource Group (standard: $RISK_ACR_RESOURCE_GROUP eller rg-risk-shared)
  --entra-client-id <guid>      Entra App Client ID (standard: $RISK_ENTRA_CLIENT_ID)
  --backend-image <digest-ref>  Promovér eksisterende backend @sha256-digest (uden rebuild)
  --frontend-image <digest-ref> Promovér eksisterende frontend @sha256-digest (uden rebuild)
  --skip-verify                 Spring ./scripts/verify.sh over
  --dry-run                     Validér miljø, login, Key Vault og Bicep what-if uden at ændre noget
  --yes                         Spring interaktiv bekræftelse over ved prod
  -h, --help                    Vis denne hjælp

Miljøfiler:
  Hvis .env.deploy.<env> (f.eks. .env.deploy.dev) findes i projektroden, indlæses den automatisk.
USAGE
}

if [[ $# -lt 1 ]]; then
  usage
  exit 2
fi

case "$1" in
  -h|--help) usage; exit 0 ;;
esac

ENV_NAME="$1"
shift

case "$ENV_NAME" in
  dev|test|prod) ;;
  *) echo "FEJL: Ukendt miljø '$ENV_NAME'. Brug dev, test eller prod." >&2; exit 2 ;;
esac

# Indlæs valgfri lokal miljøfil (.env.deploy.<env>), hvis den findes
ENV_FILE="$ROOT_DIR/.env.deploy.$ENV_NAME"
if [[ -f "$ENV_FILE" ]]; then
  echo "Indlæser konfiguration fra $ENV_FILE"
  set -a
  # shellcheck disable=SC1090
  source "$ENV_FILE"
  set +a
fi

RG="${AZURE_RESOURCE_GROUP:-rg-risk-$ENV_NAME}"
ACR_NAME="${RISK_ACR_NAME:-riskmvpacr}"
ACR_RG="${RISK_ACR_RESOURCE_GROUP:-rg-risk-shared}"
ENTRA_CLIENT_ID="${RISK_ENTRA_CLIENT_ID:-}"
BACKEND_IMAGE=""
FRONTEND_IMAGE=""
SKIP_VERIFY=false
DRY_RUN=false
AUTO_YES=false

while [[ $# -gt 0 ]]; do
  case "$1" in
    -g|--resource-group) RG="${2:?mangler værdi}"; shift 2 ;;
    --acr) ACR_NAME="${2:?mangler værdi}"; shift 2 ;;
    --acr-rg) ACR_RG="${2:?mangler værdi}"; shift 2 ;;
    --entra-client-id) ENTRA_CLIENT_ID="${2:?mangler værdi}"; shift 2 ;;
    --backend-image) BACKEND_IMAGE="${2:?mangler værdi}"; shift 2 ;;
    --frontend-image) FRONTEND_IMAGE="${2:?mangler værdi}"; shift 2 ;;
    --skip-verify) SKIP_VERIFY=true; shift ;;
    --dry-run) DRY_RUN=true; shift ;;
    --yes) AUTO_YES=true; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "FEJL: Ukendt flag '$1'" >&2; usage; exit 2 ;;
  esac
done

step() {
  printf "\n\033[1;34m==> %s\033[0m\n" "$1"
}

step "1/5 Pre-flight: værktøjer, Azure-session og miljøvariabler"

for tool in az jq docker; do
  command -v "$tool" >/dev/null 2>&1 || { echo "FEJL: '$tool' er ikke installeret." >&2; exit 1; }
done

GUID_RE='^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$'
if [[ -z "$ENTRA_CLIENT_ID" || "$ENTRA_CLIENT_ID" == "00000000-0000-0000-0000-000000000000" || ! "$ENTRA_CLIENT_ID" =~ $GUID_RE ]]; then
  echo "FEJL: RISK_ENTRA_CLIENT_ID skal være et gyldigt Entra App Client ID (GUID)." >&2
  echo "Sæt RISK_ENTRA_CLIENT_ID i .env.deploy.$ENV_NAME eller send --entra-client-id <guid>." >&2
  exit 2
fi

if [[ -n "$BACKEND_IMAGE" || -n "$FRONTEND_IMAGE" ]]; then
  if [[ -z "$BACKEND_IMAGE" || -z "$FRONTEND_IMAGE" ]]; then
    echo "FEJL: Både --backend-image og --frontend-image skal angives ved digest-promovering." >&2
    exit 2
  fi
fi

SUB_NAME="$(az account show --query name -o tsv 2>/dev/null)" || {
  echo "FEJL: Du er ikke logget ind i Azure CLI. Kør 'az login' først." >&2
  exit 1
}
echo "Azure subscription : $SUB_NAME"
echo "Miljø              : $ENV_NAME"
echo "Resource Group     : $RG"
echo "ACR                : $ACR_NAME ($ACR_RG)"
echo "Entra Client ID    : $ENTRA_CLIENT_ID"

az group show -n "$RG" >/dev/null 2>&1 || {
  echo "FEJL: Resource Group '$RG' findes ikke i den aktive Azure subscription." >&2
  exit 1
}

if ! az extension show --name containerapp >/dev/null 2>&1; then
  echo "Installerer Azure CLI extension 'containerapp'..."
  az extension add --name containerapp --upgrade --yes
fi

if [[ "$ENV_NAME" == "prod" && "$DRY_RUN" == "false" && "$AUTO_YES" == "false" ]]; then
  printf "\n\033[1;33mADVARSEL: Du er ved at deploye til PRODUKTION (%s).\033[0m\n" "$RG"
  read -r -p "Skriv 'DEPLOY PROD' for at fortsætte: " CONFIRM
  if [[ "$CONFIRM" != "DEPLOY PROD" ]]; then
    echo "Afbrudt af bruger."
    exit 1
  fi
fi

if [[ "$SKIP_VERIFY" == "false" ]]; then
  step "2/5 Lokal verifikation (scripts/verify.sh)"
  "$ROOT_DIR/scripts/verify.sh"
else
  step "2/5 Lokal verifikation sprunget over (--skip-verify)"
fi

export RISK_ACR_NAME="$ACR_NAME"
export RISK_ACR_RESOURCE_GROUP="$ACR_RG"
export RISK_ENTRA_CLIENT_ID="$ENTRA_CLIENT_ID"

if [[ "$DRY_RUN" == "true" ]]; then
  step "3/5 Dry-run: kontrollerer Key Vault og Bicep what-if"
  VAULT="$(az keyvault list -g "$RG" --query "[?tags.application=='risk-management-mvp'] | [0].name" -o tsv)"
  [[ -n "$VAULT" ]] || { echo "FEJL: Ingen Key Vault med tag application=risk-management-mvp i $RG." >&2; exit 1; }
  echo "Key Vault fundet: $VAULT"
  az deployment group what-if -g "$RG" \
    -f "$ROOT_DIR/infra/bicep/main.bicep" \
    -p "$ROOT_DIR/infra/bicep/env/$ENV_NAME.bicepparam" \
    -p deployApps=false deployMigrationJob=true
  printf "\n\033[1;32m✔ Dry-run gennemført uden fejl.\033[0m\n"
  exit 0
fi

if [[ -z "$BACKEND_IMAGE" ]]; then
  step "3/5 Bygger linux/amd64 images, tjekker non-root og pusher til $ACR_NAME.azurecr.io"
  docker info >/dev/null 2>&1 || { echo "FEJL: Docker daemon kører ikke." >&2; exit 1; }

  az acr login --name "$ACR_NAME" >/dev/null
  REGISTRY="$ACR_NAME.azurecr.io"
  GIT_SHA="$(git rev-parse --short=12 HEAD 2>/dev/null || date -u +%Y%m%d%H%M%S)"
  DIRTY=""
  if [[ -n "$(git status --porcelain 2>/dev/null || true)" ]]; then
    DIRTY="-dirty-$(date -u +%H%M%S)"
  fi
  TAG="${ENV_NAME}-${GIT_SHA}${DIRTY}"

  META_DIR="$(mktemp -d)"
  trap 'rm -rf "$META_DIR"' EXIT

  for kind in backend frontend; do
    REF="$REGISTRY/risk-$kind:$TAG"
    META_FILE="$META_DIR/$kind.json"
    echo "Bygger og pusher $REF (linux/amd64)..."
    docker buildx build \
      --platform linux/amd64 \
      --pull \
      --push \
      --metadata-file "$META_FILE" \
      -t "$REF" \
      "$ROOT_DIR/$kind"

    DIGEST="$(jq -r '.["containerimage.digest"] // empty' "$META_FILE")"
    if [[ ! "$DIGEST" =~ ^sha256:[a-f0-9]{64}$ ]]; then
      echo "FEJL: Kunne ikke aflæse gyldigt sha256-digest for $REF (fik '$DIGEST')." >&2
      exit 1
    fi

    DIGEST_REF="$REGISTRY/risk-$kind@$DIGEST"
    UID_CHECK="$(docker run --rm --platform linux/amd64 --entrypoint id "$DIGEST_REF" -u)"
    if [[ "$UID_CHECK" == "0" ]]; then
      echo "FEJL: $DIGEST_REF kører som root (uid=0) – afbryder deploy." >&2
      exit 1
    fi
    echo "  OK ($DIGEST_REF, uid=$UID_CHECK)"

    if [[ "$kind" == "backend" ]]; then
      BACKEND_IMAGE="$DIGEST_REF"
    else
      FRONTEND_IMAGE="$DIGEST_REF"
    fi
  done
else
  step "3/5 Bruger eksisterende @sha256-digests (ingen rebuild)"
  echo "  Backend : $BACKEND_IMAGE"
  echo "  Frontend: $FRONTEND_IMAGE"
fi

step "4/5 Kører idempotent Bicep-deploy + Alembic migrationsjob + smoke test"
"$ROOT_DIR/infra/bicep/deploy.sh" "$ENV_NAME" "$RG" "$BACKEND_IMAGE" "$FRONTEND_IMAGE"

step "5/5 Gemmer seneste deployed digests lokalt"
mkdir -p "$ROOT_DIR/build"
cat << META > "$ROOT_DIR/build/last-deploy-$ENV_NAME.env"
# Genereret af scripts/deploy-azure.sh ($(date -u +%Y-%m-%dT%H:%M:%SZ))
ENV_NAME=$ENV_NAME
AZURE_RESOURCE_GROUP=$RG
BACKEND_IMAGE=$BACKEND_IMAGE
FRONTEND_IMAGE=$FRONTEND_IMAGE
META

printf "\n\033[1;32m✔ Deploy til %s gennemført! Digests gemt i build/last-deploy-%s.env\033[0m\n" "$ENV_NAME" "$ENV_NAME"
