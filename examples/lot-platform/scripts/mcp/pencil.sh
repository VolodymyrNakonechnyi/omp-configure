#!/usr/bin/env bash
set -euo pipefail
BIN="${PENCIL_MCP:-$HOME/.claude/bin/pencil-mcp}"
if [ ! -x "$BIN" ]; then
  echo "pencil-mcp not found at $BIN; install Pencil (pen.dev) or set PENCIL_MCP" >&2
  exit 127
fi
exec "$BIN" "$@"
