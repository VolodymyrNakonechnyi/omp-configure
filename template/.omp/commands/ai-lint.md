---
description: Validate every skill, agent, command, rule and MCP server, then fix what the linter reports
---

Run `pnpm ai:lint`. For each problem:

1. Open the reported file and fix the cause at the source under `.omp/` (skills, agents, commands, rules, hooks, tools, mcp.json); `docs/ai/CATALOG.md` is generated.
2. A skill description must say what the skill covers and when to load it; rewrite it in that shape instead of padding it.
3. Re-run `pnpm ai:lint` until it is clean, then run `pnpm ai:fix` so the catalog follows.

Report the problems you fixed in a short list.
