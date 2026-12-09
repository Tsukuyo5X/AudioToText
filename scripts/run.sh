#!/usr/bin/env bash
# Start AudioToText from the project virtual environment.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
if [[ ! -x "$ROOT/.venv/bin/python" ]]; then
  echo "The virtual environment is missing. Run ./scripts/setup.sh first." >&2
  exit 1
fi
exec "$ROOT/.venv/bin/python" -m app "$@"
