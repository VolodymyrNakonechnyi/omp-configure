# Lot-Platform – always-on rules

- Never push to `main`, never merge, never use `--no-verify` or `--force` (only `--force-with-lease` on your own branch). Leave work on the current branch for a human.
- Never read or print `.env` files; use `.env.example`. Do not edit `apps/api/drizzle/**` or lockfiles by hand.
- Lot statuses change only through the State pattern (`LotContext` → `changeStatus`); money is a decimal string, never compared as a JS number.
- New request/response shapes go to `packages/shared` as Zod schemas first; the API validates with `@Body/@Query/@Param({ schema })`.
- Behaviour changes need an OpenSpec change (`/opsx-propose`, `/spec-from-finding`); load `spec-driven-flow`.
- AI configuration lives only in `.omp/` (agents, skills, commands, rules, hooks, tools, mcp.json); run `pnpm ai:fix` after changing it. `docs/ai/CATALOG.md` is generated.
- Call `project_status` at the start of a task and `codeqa_analyze` before deciding what to fix.
