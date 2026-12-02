# Always-on rules

- Never push to `main`, never merge, never use `--no-verify` or `--force` (only `--force-with-lease` on your own branch). Leave work on the current branch for a human.
- Never read or print `.env` files; use `.env.example`. Do not edit generated files (see `.omp/protected-paths.txt`) or lockfiles by hand.
- Domain invariants live in the `project-domain` skill and code conventions in `project-conventions`; load them before changing or reviewing code.
- Behaviour changes need an OpenSpec change (`/opsx-propose`, `/spec-from-finding`); load `spec-driven-flow`.
- AI configuration lives only in `.omp/` (agents, skills, commands, rules, hooks, tools, mcp.json); run `pnpm ai:fix` after changing it. `docs/ai/CATALOG.md` is generated.
- Call `project_status` at the start of a task and `codeqa_analyze` before deciding what to fix.
