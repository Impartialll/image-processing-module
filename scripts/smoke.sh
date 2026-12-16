#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

url="${1:-http://127.0.0.1:8000}"
key="$(sed -n 's/^API_KEY=//p' .env)"
file="$(mktemp)"
trap 'rm -f "${file}"' EXIT
echo "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==" | base64 -d > "${file}"

status() { curl -s -o /dev/null -w '%{http_code}' "$@"; }
check() {
  if [[ "$2" != "$3" ]]; then
    echo "FAIL $1: expected $3, got $2"
    exit 1
  fi
  echo "OK   $1: $2"
}

check "live" "$(status "${url}/health/live")" 200
check "page" "$(status "${url}/")" 200
check "no key" "$(status -F "file=@${file}" -F width=1 "${url}/api/v1/images/resize")" 401
check "resize" "$(status -H "X-API-Key: ${key}" -F "file=@${file}" -F width=1 "${url}/api/v1/images/resize")" 200
check "crop" "$(status -H "X-API-Key: ${key}" -F "file=@${file}" -F x=0 -F y=0 -F width=1 -F height=1 "${url}/api/v1/images/crop")" 200
