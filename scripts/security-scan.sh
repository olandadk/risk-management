#!/usr/bin/env bash
# Lokal, Docker-baseret ækvivalent af CI-jobbet `security` og image-scanningen (06 Fase 12, Gate E).
# Kræver kun Docker og uv (~/.local/bin/uv) på værten – ingen øvrige installationer.
#
#   1. Gitleaks     – secret scan af git-historikken
#   2. Semgrep      – SAST (p/python, p/typescript, p/react, p/dockerfile)
#   3. pip-audit    – backendens låste afhængigheder (uv.lock, uden dev)
#   4. npm audit    – frontendens produktionsafhængigheder (high+)
#   5. Trivy config – misconfiguration i Dockerfiles/IaC (HIGH, CRITICAL)
#   6. Docker build – risk-backend:local og risk-frontend:local
#   7. Trivy image  – HIGH/CRITICAL med --ignore-unfixed
#   8. Syft         – CycloneDX-SBOM til build/sbom/*.cdx.json
#
# Alle trin køres; scriptet afslutter med exitkode 1, hvis et trin fejlede.
# Brug: scripts/security-scan.sh [--skip-build]
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="$ROOT/build"
SBOM_DIR="$OUT/sbom"
UV="${UV:-$HOME/.local/bin/uv}"
command -v "$UV" >/dev/null 2>&1 || UV="uv"

# Fastlåste scannerversioner (samme som .github/workflows/ci.yml og release.yml).
GITLEAKS_IMAGE="zricethezav/gitleaks:v8.30.1"
SEMGREP_IMAGE="semgrep/semgrep:1.188.0"
TRIVY_IMAGE="aquasec/trivy:0.77.0"
SYFT_IMAGE="anchore/syft:v1.57.2"
PIP_AUDIT_VERSION="2.10.1"

BACKEND_IMAGE="risk-backend:local"
FRONTEND_IMAGE="risk-frontend:local"
SKIP_BUILD=0
[[ "${1:-}" == "--skip-build" ]] && SKIP_BUILD=1

mkdir -p "$SBOM_DIR"
RESULTS=()
run_step() { # run_step <navn> <kommando...>
  local name="$1"; shift
  echo
  echo "=================================================================="
  echo "== $name"
  echo "=================================================================="
  if "$@"; then
    RESULTS+=("PASS  $name")
  else
    RESULTS+=("FAIL  $name")
  fi
}

gitleaks_scan() {
  # Fejler også, hvis git-historikken ikke kunne læses (gitleaks returnerer ellers 0 ved 0 commits).
  # Undtagelser: .gitleaksignore i repo-roden (fingerprints) indlæses automatisk.
  local log rc
  log="$(docker run --rm -v "$ROOT:/repo:ro" -w /repo \
    -e GIT_CONFIG_COUNT=1 -e GIT_CONFIG_KEY_0=safe.directory -e GIT_CONFIG_VALUE_0=/repo \
    "$GITLEAKS_IMAGE" \
    git /repo --redact --no-banner --no-color 2>&1)"
  rc=$?
  echo "$log"
  [[ "$rc" == 0 ]] && ! grep -q " ERR \| 0 commits scanned" <<<"$log"
}

semgrep_scan() {
  docker run --rm -v "$ROOT:/src" -w /src "$SEMGREP_IMAGE" \
    semgrep scan --metrics=off --error --quiet \
    --config p/python --config p/typescript --config p/react --config p/dockerfile \
    --exclude frontend/src/api/generated --exclude 'frontend/dist' --exclude 'build' \
    --exclude 'node_modules' --exclude '.venv'
}

pip_audit_scan() {
  "$UV" export --frozen --no-dev --no-emit-project --format requirements-txt \
    --project "$ROOT/backend" -o "$OUT/backend-requirements.txt" >/dev/null &&
    "$UV" tool run --from "pip-audit==$PIP_AUDIT_VERSION" pip-audit \
      -r "$OUT/backend-requirements.txt" --strict --no-deps --disable-pip --progress-spinner off
}

npm_audit_scan() {
  "$ROOT/scripts/npm-docker.sh" audit --omit=dev --audit-level=high
}

trivy() {
  docker run --rm \
    -v /var/run/docker.sock:/var/run/docker.sock \
    -v risk-mvp-trivy-cache:/root/.cache/ \
    -v "$ROOT:/repo:ro" \
    "$TRIVY_IMAGE" "$@"
}

trivy_config_scan() {
  trivy config --quiet --exit-code 1 --severity HIGH,CRITICAL \
    --skip-dirs /repo/frontend/node_modules --skip-dirs /repo/backend/.venv /repo
}

build_images() {
  # --pull: scan mod aktuelle base-images (som i CI), ikke et forældet lokalt cache-lag.
  docker build -q --pull -t "$BACKEND_IMAGE" "$ROOT/backend" &&
    docker build -q --pull -t "$FRONTEND_IMAGE" "$ROOT/frontend"
}

trivy_image_scan() {
  local rc=0 image
  for image in "$BACKEND_IMAGE" "$FRONTEND_IMAGE"; do
    echo "-- $image"
    trivy image --quiet --exit-code 1 --severity HIGH,CRITICAL --ignore-unfixed "$image" || rc=1
  done
  return "$rc"
}

syft_sbom() {
  local rc=0 image name
  for image in "$BACKEND_IMAGE" "$FRONTEND_IMAGE"; do
    name="${image%%:*}"
    docker run --rm -v /var/run/docker.sock:/var/run/docker.sock "$SYFT_IMAGE" \
      "docker:$image" -q -o cyclonedx-json >"$SBOM_DIR/$name.cdx.json" || rc=1
    echo "  $SBOM_DIR/$name.cdx.json ($(wc -c <"$SBOM_DIR/$name.cdx.json" | tr -d ' ') bytes)"
  done
  return "$rc"
}

run_step "Gitleaks (secret scan)" gitleaks_scan
run_step "Semgrep (SAST)" semgrep_scan
run_step "pip-audit (backend/uv.lock, --no-dev)" pip_audit_scan
run_step "npm audit (frontend, --omit=dev, high+)" npm_audit_scan
run_step "Trivy config (Dockerfiles/IaC)" trivy_config_scan
if [[ "$SKIP_BUILD" == "0" ]]; then
  run_step "Docker build (risk-backend:local, risk-frontend:local)" build_images
fi
run_step "Trivy image (HIGH/CRITICAL, ignore-unfixed)" trivy_image_scan
run_step "Syft SBOM (CycloneDX JSON)" syft_sbom

echo
echo "== Resultat"
FAILED=0
for r in "${RESULTS[@]}"; do
  echo "  $r"
  [[ "$r" == FAIL* ]] && FAILED=1
done
exit "$FAILED"
