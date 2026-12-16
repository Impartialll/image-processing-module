#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ -f .env ]]; then
  echo ".env already exists"
  exit 0
fi

key="$(od -An -N32 -tx1 /dev/urandom | tr -d ' \n')"
umask 077
sed "s/^API_KEY=.*/API_KEY=${key}/" .env.example > .env
echo ".env created"
