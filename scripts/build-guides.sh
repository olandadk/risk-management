#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

OPEN_PDF=false
for arg in "$@"; do
  case "$arg" in
    --open) OPEN_PDF=true ;;
    *)
      echo "Ukendt flag: $arg"
      echo "Brug: scripts/build-guides.sh [--open]"
      exit 2
      ;;
  esac
done

for tool in pandoc weasyprint; do
  if ! command -v "$tool" >/dev/null 2>&1; then
    echo "FEJL: '$tool' blev ikke fundet i PATH."
    exit 1
  fi
done

GUIDES_DIR="docs/guides"
OUTPUT_DIR="$GUIDES_DIR/output"
TEMPLATE="$ROOT_DIR/$GUIDES_DIR/guide-template.html"
STYLESHEET="$ROOT_DIR/$GUIDES_DIR/guide-style.css"

mkdir -p "$OUTPUT_DIR"
TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

GUIDES=(
  "01-operatorguide"
  "02-administratorguide"
  "03-brugerguide"
)

for guide in "${GUIDES[@]}"; do
  SRC="$GUIDES_DIR/${guide}.md"
  HTML="$TMP_DIR/${guide}.html"
  PDF="$OUTPUT_DIR/${guide}.pdf"

  if [[ ! -f "$SRC" ]]; then
    echo "FEJL: Mangler kildefil $SRC"
    exit 1
  fi

  echo "Bygger $PDF ..."
  pandoc "$SRC" \
    --from=markdown+task_lists-tex_math_dollars \
    --to=html5 \
    --template="$TEMPLATE" \
    --embed-resources \
    --toc --toc-depth=2 \
    -V lang=da \
    -V toc-title="Indholdsfortegnelse" \
    --css="$STYLESHEET" \
    -o "$HTML"

  weasyprint "$HTML" "$PDF"
done

printf "\033[1;32m✔ Alle 3 PDF-vejledninger er bygget i %s/\033[0m\n" "$OUTPUT_DIR"

if [[ "$OPEN_PDF" == "true" ]]; then
  open "$OUTPUT_DIR"/*.pdf
fi
