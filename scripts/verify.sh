#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"
export PATH="$ROOT_DIR/backend/.venv/bin:/opt/homebrew/opt/node@22/bin:/opt/homebrew/bin:$PATH"

WITH_SECURITY=false
WITH_GUIDES=false
for arg in "$@"; do
  case "$arg" in
    --with-security) WITH_SECURITY=true ;;
    --with-guides) WITH_GUIDES=true ;;
    *)
      echo "Ukendt flag: $arg"
      echo "Brug: scripts/verify.sh [--with-security] [--with-guides]"
      exit 2
      ;;
  esac
done

step() {
  printf "\n\033[1;34m==> %s\033[0m\n" "$1"
}

if [[ ! -x "backend/.venv/bin/pytest" ]]; then
  echo "FEJL: backend/.venv mangler. Kør: uv sync --frozen --project backend --python 3.12"
  exit 1
fi

if [[ ! -x "frontend/node_modules/.bin/tsc" ]]; then
  echo "FEJL: frontend/node_modules mangler. Kør først: npm --prefix frontend ci"
  exit 1
fi

step "1/4 Kontrakter & OpenAPI-synkronisering"
scripts/verify-contracts.sh
backend/.venv/bin/pytest scripts/tests -q
npm --prefix frontend run api:check

step "2/4 Backend – ruff, black, mypy"
backend/.venv/bin/ruff check backend
backend/.venv/bin/black --check backend
backend/.venv/bin/mypy backend/app

step "3/4 Backend – pytest"
if [[ -n "${RISK_TEST_DATABASE_URL:-}" ]] || nc -z localhost 5432 >/dev/null 2>&1; then
  export RISK_TEST_DATABASE_URL="${RISK_TEST_DATABASE_URL:-postgresql+psycopg://risk_owner:local_dev_password@127.0.0.1:5432/risk_mvp}"
  echo "PostgreSQL fundet – kører alle tests inkl. integration ($RISK_TEST_DATABASE_URL)"
  backend/.venv/bin/pytest backend/tests -q
else
  echo "Ingen lokal PostgreSQL på port 5432 – kører unit-tests (-m 'not integration')"
  echo "Tip: Start DB med 'docker compose up -d postgres' for fulde integrationstests."
  backend/.venv/bin/pytest backend/tests -m "not integration" -q
fi

step "4/4 Frontend – lint, test, build"
npm --prefix frontend run lint
npm --prefix frontend run test
npm --prefix frontend run build

if [[ "$WITH_SECURITY" == "true" ]]; then
  step "Ekstra: Security scan (scripts/security-scan.sh)"
  scripts/security-scan.sh
fi

if [[ "$WITH_GUIDES" == "true" ]] && [[ -x "scripts/build-guides.sh" ]]; then
  step "Ekstra: Byg PDF-vejledninger"
  scripts/build-guides.sh
fi

printf "\n\033[1;32m✔ Alle verifikationstjek bestået!\033[0m\n"
