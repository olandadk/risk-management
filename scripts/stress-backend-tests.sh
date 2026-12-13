#!/usr/bin/env bash
# Stabilitetskørsel af backend-testsuiten (Fase 12, F12-10): gentagne kørsler i skiftevis
# fast og tilfældig rækkefølge (pytest-random-order, global spredning) for at afsløre
# rækkefølge- og tidsafhængige tests. Kræver RISK_TEST_DATABASE_URL som `pytest backend/tests`.
#
# Brug: scripts/stress-backend-tests.sh [antal-kørsler=10] [ekstra pytest-argumenter...]
# Afslutter med exitkode 1, hvis blot én kørsel fejler; seed og fejlede tests logges, så en
# fejl kan genskabes med `pytest backend/tests --random-order-seed=<seed>`.
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RUNS="${1:-10}"
shift || true
PYTEST="${PYTEST:-$ROOT/backend/.venv/bin/pytest}"
LOG_DIR="${STRESS_LOG_DIR:-$(mktemp -d)}"
failures=0

for i in $(seq 1 "$RUNS"); do
  if (( i % 2 == 0 )); then
    seed=$(( (RANDOM << 15) | RANDOM ))
    order=(--random-order-bucket=global "--random-order-seed=$seed")
    label="tilfældig (seed $seed)"
  else
    order=()
    label="fast"
  fi
  log="$LOG_DIR/run-$i.log"
  if "$PYTEST" "$ROOT/backend/tests" -q -p no:cacheprovider ${order[@]+"${order[@]}"} "$@" >"$log" 2>&1; then
    echo "kørsel $i/$RUNS [$label]: $(tail -1 "$log")"
  else
    failures=$((failures + 1))
    echo "kørsel $i/$RUNS [$label]: FEJL – $(tail -1 "$log")"
    grep -E '^(FAILED|ERROR) ' "$log" | sed 's/^/    /'
  fi
done

echo "Logs: $LOG_DIR"
if (( failures > 0 )); then
  echo "$failures af $RUNS kørsler fejlede"
  exit 1
fi
echo "Alle $RUNS kørsler bestod"
