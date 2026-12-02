---
name: quality-gate
description: Decision rules for Lot-Platform branches and OpenSpec changes – when the quality team says pass, pass-with-actions or block, which rules `pnpm review` applies automatically and which the agents add, and how to order the backlog. Load when reviewing a change, deciding whether a branch is ready to merge, or what the team should do first.
---

# Quality gate

A change is judged in two layers. `pnpm review <change> --base <branch>` (tool `quality_review`) applies the **evidence rules** and writes `docs/quality/reviews/<change>/REVIEW.md` and `evidence.json`. The agent team then adds **judgement rules**; it may tighten the verdict on its own, but may loosen it only with a written reason in the report.

## Evidence rules (automatic, `scripts/review/review.mjs`)

Block if any:

1. `pnpm typecheck` or `pnpm lint` fails;
2. `openspec validate <change> --strict` fails;
3. a test suite touched by the change fails **and** passed on the merge-base (regression) or did not exist there (new failing suite) – a suite that fails on the base too is an action, not a blocker;
4. a scenario of the change has a failing test;
5. codeqa (`scripts/quality/compare.sh`) shows the grade dropped by a letter, or a new `high`/`critical` security finding in a changed file;
6. astqa diff (`tools/astqa`, see `ast-analysis`) shows a new `high` AST finding (raw SQL with a value, a guarded route made public) in a changed file.

Pass with actions if no blocker but any:

- a scenario of the change has no test whose name quotes it;
- an unchecked task in `tasks.md`;
- a changed file is `high`/`critical` risk and no test references it;
- a new codeqa finding in a changed file (complexity, long function, duplication, lint, security);
- a project stream rule (`.omp/rules`) matches a changed file;
- astqa diff reports an attention item (access widened on a route that keeps an open finding) or a new `medium`/`low` AST finding;
- the quality index fell by more than 1 point.

## Judgement rules (agents)

Block if any:

- `security-auditor` shows a concrete exploit (who, which request, what they gain) in the changed code;
- a `lot-domain` invariant is violated and a regression test demonstrates it;
- `code-reviewer` leaves a `blocker` comment with file:line;
- a change in `apps/api/src/db/schema.ts` comes without a generated migration.

Pass with actions if `code-reviewer` leaves `major` comments or `spec-steward` finds spec drift (code does something no requirement describes).

## Backlog order

1. blockers – security, broken invariants, regressions;
2. uncovered scenarios of the change (owner `test-engineer`; test name = scenario title);
3. `high`-risk changed files without tests;
4. new findings in changed files (refactor, long functions, duplication);
5. pre-existing failures and project-wide debt – recorded, not blocking.

Each item needs owner, files, action and evidence.
