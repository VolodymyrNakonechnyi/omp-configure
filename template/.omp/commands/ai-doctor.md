---
description: Health check of the oh-my-pi setup – lint, catalog, OpenSpec, stream rules, hooks, custom tools, MCP servers
---

Run and report each as ✔/✖ with one line of evidence:

1. `pnpm ai:check` – lint, catalog, OpenSpec, rules loaded by omp.
2. `omp ttsr list` – every rule in `.omp/rules` is loaded; `omp ttsr scan apps packages` – current violations.
3. For each server in `.omp/mcp.json`: the command exists (`command -v`), npm versions are pinned.
4. Hooks: import `checkPath`/`checkBash` from `.omp/hooks/policy.ts` with node and confirm `.env`, `git push origin main` and `--no-verify` are blocked while normal edits pass; call `project_status` to confirm the custom tools load.
5. `openspec list` – open changes and their task progress.

Finish with the three most useful fixes.
