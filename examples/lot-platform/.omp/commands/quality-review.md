---
description: Review the current diff against the Lot-Platform conventions and domain invariants, with file:line findings
argument-hint: '[base ref, default main]'
---

Base: `$ARGUMENTS` or `main`.

Load `lot-domain`, `nestjs-conventions` and `react-query-conventions`. Review `git diff <base>...HEAD`:

- correctness first: transitions outside the State pattern, money compared as numbers, missing re-checks inside bid transactions, guards on new endpoints, Zod schema missing in `@app/contracts`;
- then contracts drift between api, client and admin;
- then tests: is every new behaviour covered by a spec scenario and a test?

Output findings as `file:line – severity – problem – fix`. Severity: blocker, major, minor, nit. No praise, no summary of the diff.
