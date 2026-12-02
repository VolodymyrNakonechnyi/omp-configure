---
description: Review the current diff against the project conventions and domain invariants, with file:line findings
argument-hint: '[base ref, default main]'
---

Base: `$ARGUMENTS` or `main`.

Load `project-domain` and `project-conventions`. Review `git diff <base>...HEAD`:

- correctness first: broken domain invariants, transitions outside the state model, money compared as floats, guards on new endpoints, request shapes without a shared schema;
- then contracts drift between api, client and admin;
- then tests: is every new behaviour covered by a spec scenario and a test?

Output findings as `file:line – severity – problem – fix`. Severity: blocker, major, minor, nit. No praise, no summary of the diff.
