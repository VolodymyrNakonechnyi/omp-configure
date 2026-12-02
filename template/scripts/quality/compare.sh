#!/usr/bin/env bash
set -euo pipefail
ROOT="$(git rev-parse --show-toplevel)"
BASE="${1:-main}"
OUT="${2:-$ROOT/.quality/compare}"
if command -v codeqa >/dev/null 2>&1; then
  CODEQA=(codeqa)
elif [ -n "${CODEQA_HOME:-}" ]; then
  CODEQA=(env "PYTHONPATH=$CODEQA_HOME/src" "${CODEQA_PYTHON:-$CODEQA_HOME/.venv/bin/python}" -m codeqa.cli)
else
  echo "codeqa not found: install it (pip install -e <codeqa checkout>) or set CODEQA_HOME" >&2
  exit 2
fi
CONFIG=()
if [ -f "$ROOT/codeqa.yaml" ]; then
  CONFIG=(--config "$ROOT/codeqa.yaml")
fi
"${CODEQA[@]}" compare "$ROOT" --base "$BASE" --out "$OUT" "${CONFIG[@]}"
