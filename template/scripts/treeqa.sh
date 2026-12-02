#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV="${TREEQA_VENV:-$ROOT/tools/treeqa/.venv}"
export PIP_DISABLE_PIP_VERSION_CHECK=1
if [ ! -x "$VENV/bin/treeqa" ]; then
  python3 -m venv "$VENV" >&2
  "$VENV/bin/pip" install --quiet --editable "$ROOT/tools/treeqa[dev]" >&2
fi
cd "$ROOT"
exec "$VENV/bin/treeqa" --root "$ROOT" "$@"
