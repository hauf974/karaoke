#!/usr/bin/env bash
# Lance la recette Playwright dans des conteneurs dédiés, puis les supprime
# (base et bibliothèque de test comprises). Depuis la racine du dépôt :
#   ./e2e/run.sh              tous les scénarios
#   ./e2e/run.sh -g paroles   arguments transmis à `playwright test`
# Captures : e2e/artifacts/screenshots/, rapport : e2e/artifacts/report/.
set -euo pipefail
cd "$(dirname "$0")/.."
E2E_UID=$(id -u)
E2E_GID=$(id -g)
export E2E_UID E2E_GID
# Créé ici, sinon Docker le créerait au nom de root.
mkdir -p e2e/artifacts
compose=(docker compose -f compose.e2e.yml)
trap '"${compose[@]}" down --volumes --remove-orphans >/dev/null 2>&1' EXIT
"${compose[@]}" build
"${compose[@]}" run --rm e2e npx playwright test "$@"
