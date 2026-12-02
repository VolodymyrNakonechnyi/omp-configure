---
description: Commit staged work as a Conventional Commit that passes the husky hooks, without bypassing them
argument-hint: '[scope or hint]'
---

1. `git status` and `git diff --staged`; refuse to stage `.env`, `dist/`, `node_modules/`.
2. If `.omp`, `openspec` or `AGENTS.md` changed, run `pnpm ai:check` first.
3. Write `type(scope): subject` (≤ 72 chars, imperative) and a body wrapped at 100 chars explaining why. Types: feat, fix, refactor, test, docs, chore, ci, build, perf.
4. `git commit`; if a hook fails, fix the cause and commit again. Never use `--no-verify`.
