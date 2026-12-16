#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

version="${1:-$(git rev-parse --short HEAD)}"
mkdir -p .deploy
previous="$(cat .deploy/current 2>/dev/null || true)"

./scripts/init-env.sh
echo "Deploying ${version}"
APP_VERSION="${version}" docker compose build app

if APP_VERSION="${version}" docker compose up -d --no-build --wait --wait-timeout 90; then
  echo "${version}" > .deploy/current
  echo "Version ${version} is running"
  exit 0
fi

APP_VERSION="${version}" docker compose logs --tail 30 app || true
if [[ -n "${previous}" ]]; then
  echo "Rolling back to ${previous}"
  APP_VERSION="${previous}" docker compose up -d --no-build --wait --wait-timeout 90
fi
exit 1
