#!/usr/bin/env bash
set -euo pipefail
ROOT="$(git rev-parse --show-toplevel)"
OUT="$ROOT/.quality"
if [ $# -gt 0 ] && [ "${1#-}" = "$1" ]; then
  OUT="$1"
  shift
fi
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
"${CODEQA[@]}" analyze "$ROOT" --out "$OUT" --top 20 "${CONFIG[@]}" "$@"
