#!/usr/bin/env bash
set -euo pipefail
usage() {
  echo "usage: install.sh <project-dir> [--example lot-platform] [--tools astqa,treeqa,codeqa] [--force]" >&2
  exit 2
}
[ $# -ge 1 ] || usage
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET="$(cd "$1" && pwd)"
shift
EXAMPLE=""
TOOLS="astqa,treeqa"
FORCE=0
while [ $# -gt 0 ]; do
  case "$1" in
    --example) EXAMPLE="$2"; shift 2 ;;
    --tools) TOOLS="$2"; shift 2 ;;
    --force) FORCE=1; shift ;;
    *) usage ;;
  esac
done
git -C "$TARGET" rev-parse --show-toplevel >/dev/null 2>&1 || { echo "$TARGET is not a git repository" >&2; exit 1; }
if [ -d "$TARGET/.omp" ] && [ "$FORCE" -eq 0 ]; then
  echo "$TARGET/.omp exists; rerun with --force to overwrite matching files" >&2
  exit 1
fi

cp -r "$HERE/template/.omp" "$HERE/template/scripts" "$TARGET/"
[ -f "$TARGET/AGENTS.md" ] || cp "$HERE/template/AGENTS.md" "$TARGET/AGENTS.md"
mkdir -p "$TARGET/.github/workflows"
cp "$HERE/template/.github/workflows/ai-check.yml" "$TARGET/.github/workflows/"
if [ -n "$EXAMPLE" ]; then
  cp -r "$HERE/examples/$EXAMPLE/.omp/." "$TARGET/.omp/"
  [ -d "$HERE/examples/$EXAMPLE/scripts" ] && cp -r "$HERE/examples/$EXAMPLE/scripts/." "$TARGET/scripts/"
  rm -rf "$TARGET/.omp/skills/project-domain" "$TARGET/.omp/skills/project-conventions"
fi

mkdir -p "$TARGET/tools"
IFS=',' read -ra PICK <<< "$TOOLS"
for tool in "${PICK[@]}"; do
  rm -rf "$TARGET/tools/$tool"
  cp -r "$HERE/tools/$tool" "$TARGET/tools/$tool"
done

if [ -f "$TARGET/package.json" ]; then
  node -e '
    const fs = require("fs");
    const [pkgPath, scriptsPath] = process.argv.slice(1);
    const pkg = JSON.parse(fs.readFileSync(pkgPath, "utf8"));
    const add = JSON.parse(fs.readFileSync(scriptsPath, "utf8"));
    pkg.scripts = { ...add.scripts, ...(pkg.scripts ?? {}) };
    pkg.devDependencies = { ...add.devDependencies, ...(pkg.devDependencies ?? {}) };
    fs.writeFileSync(pkgPath, JSON.stringify(pkg, null, 2) + "\n");
  ' "$TARGET/package.json" "$HERE/template/package.additions.json"
else
  echo "no package.json in $TARGET: add scripts and devDependencies from template/package.additions.json by hand" >&2
fi
for line in "node_modules/" "tools/treeqa/.venv/" ".quality/" ".cache/" "dist/ai/"; do
  grep -qxF "$line" "$TARGET/.gitignore" 2>/dev/null || echo "$line" >> "$TARGET/.gitignore"
done

cat <<MSG
installed into $TARGET
next:
  1. fill AGENTS.md, .omp/skills/project-domain and .omp/skills/project-conventions
  2. edit .omp/review.json (test dir, scanned dirs) and .omp/protected-paths.txt
  3. pnpm install (TypeScript: add tools/astqa to pnpm-workspace.yaml first, set astqa.json)
  4. pnpm exec openspec init --tools none .   # once, if there is no openspec/ yet
  5. pnpm ai:fix   # lint .omp, write docs/ai/CATALOG.md, generate the Claude Code layer
MSG
