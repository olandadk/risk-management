#!/usr/bin/env bash
# Gate A – dokument- og kontraktintegritet (docs/06-implementation-guide.md §9).
# Kører hashkontrol + OpenAPI-strukturkontrol og Redocly-lint.
# Brug: scripts/verify-contracts.sh  (PYTHON=/sti/til/python kan overstyre fortolkeren)
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON="${PYTHON:-python3}"
status=0

echo "== Gate A: hash, operationId, \$ref, path-parametre, kontraktregister"
"$PYTHON" -I "$ROOT/scripts/verify-contracts.py" || status=1

echo "== Gate A: OpenAPI lint (@redocly/cli)"
if command -v npx >/dev/null 2>&1; then
  npx --yes @redocly/cli@2.91.0 lint "$ROOT/docs/04-api-spec.yaml" || status=1
elif command -v docker >/dev/null 2>&1; then
  docker run --rm -v "$ROOT/docs:/spec:ro" redocly/cli:2.91.0 \
    lint /spec/04-api-spec.yaml || status=1
else
  echo "FEJL: hverken npx eller docker er tilgængelig – Redocly-lint ikke kørt" >&2
  status=1
fi

exit "$status"
