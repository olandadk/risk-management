#!/usr/bin/env bash
# Kører npm for frontend i en node:22-container, når Node ikke er installeret lokalt.
# node_modules ligger i et navngivet Docker-volume, så værtens mappe ikke får Linux-binærer.
# Brug: scripts/npm-docker.sh run lint   |   scripts/npm-docker.sh ci
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
exec docker run --rm \
  -v "$ROOT:/repo" \
  -v risk-mvp-frontend-node-modules:/repo/frontend/node_modules \
  -w /repo/frontend \
  -e CI=true \
  node:22-alpine npm "$@"
