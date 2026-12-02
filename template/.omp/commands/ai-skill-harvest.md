---
description: Mine recent commits, review comments and fixes for repeatable lessons and propose new or updated skills and rules
argument-hint: '[git range, default: main..HEAD]'
---

Range: `$ARGUMENTS` (use `main..HEAD` when empty).

1. Read `git log --stat` and the diffs of the range. Look for: fixes of the same mistake more than once, review feedback, invariants that a test had to protect, commands people had to discover.
2. For each lesson decide the cheapest durable home:
   - a fact agents must know → a section in an existing skill;
   - a pattern that must never appear in code → an `.omp/rules/*.md` rule (use `/ai-rule-new`);
   - a repeated multi-step task → a command in `.omp/commands/<namespace>-<name>.md`;
   - a new area of knowledge → a new skill (`/ai-skill-new`).
3. Write the proposal to `docs/ai/harvest/<YYYY-MM-DD>.md` as a table: lesson, evidence (commit sha or file:line), home, exact text to add.
4. Do not apply the proposals; ask which ones to apply.
