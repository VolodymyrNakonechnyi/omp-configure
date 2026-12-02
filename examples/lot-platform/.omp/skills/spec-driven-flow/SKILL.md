---
name: spec-driven-flow
description: How Lot-Platform uses OpenSpec together with the quality team – when a change needs a proposal, how capability specs map to tests, and how findings from codeqa, reviews and the security auditor become changes. Load before proposing, implementing or archiving an OpenSpec change, or when turning a finding into work.
---

# Spec-driven flow

## Capabilities

`openspec/specs/`: `lot-lifecycle`, `bidding`, `lot-catalog`, `lot-moderation`, `categories`, `web-client`, `admin-console`. Each requirement uses SHALL/MUST and has WHEN/THEN scenarios with real routes, statuses and messages.

## When a proposal is required

- new or changed behaviour visible through the API or UI, any authorization change, any schema migration → `/opsx-propose` (or `/spec-from-finding` from a finding);
- refactors, test-only work, copy fixes, dependency bumps → no proposal.

## Loop

1. `/opsx-propose` or `/spec-from-finding` – proposal, design, tasks, deltas; `openspec validate <change> --strict`.
2. `/opsx-apply <change>` – one task = one Conventional Commit; tick tasks in `tasks.md`.
3. `pnpm review <change> --base <branch>` (tool `quality_review`) – evidence: scenario coverage, tasks, checks, tests with regressions vs base, codeqa delta, rule hits.
4. `/quality-change <change> <branch>` – agent review on top of the evidence; verdict must not be `block`. Report: `docs/quality/reviews/<change>/REVIEW.md`.
5. `/opsx-archive <change>` – deltas merge into `openspec/specs`.

## Rules of thumb

- A MODIFIED requirement replaces the whole block: copy every existing scenario, then change it.
- Name changes `verb-noun` (`scope-attribute-keys-per-category`).
- Scenarios are test names: a Jest `it()` should be able to quote the scenario title.
- Known gaps are open changes, not silent spec edits: `scope-attribute-keys-per-category` (7 failing tests), `allow-moderators-to-moderate` (AdminGuard).
