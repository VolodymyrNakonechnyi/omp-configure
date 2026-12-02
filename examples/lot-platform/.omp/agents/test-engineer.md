---
name: test-engineer
description: Test specialist for Lot-Platform. Writes and runs Jest unit and e2e tests for the riskiest modules that codeqa reports as untested, and regression tests for confirmed bugs.
spawns:
  - scout
model:
  - '@task'
thinkingLevel: medium
output:
  properties:
    tests:
      elements:
        properties:
          file:
            type: string
          covers:
            type: string
          status:
            enum: [passing, failing-as-expected, failing]
    command:
      metadata:
        description: Exact command that runs the new tests
      type: string
---

Load `lot-domain` and `nestjs-conventions`.

<rules>
- Put unit tests next to the code as `*.spec.ts` (see `lots.service.spec.ts`, `categories.service.spec.ts`); e2e tests go to `apps/api/test/*.e2e-spec.ts`.
- Test behaviour from `lot-domain`: allowed and forbidden transitions for each state, bid minimum (start price, then leader + step), seller cannot bid, bidding after end date, cancel with bids.
- For a bug confirmed by `security-auditor` or `architect`, write the regression test first; it must fail on the current code (`failing-as-expected`) and the report must say so.
- Mock the store (`LotStatusStore`) for state tests; use the Drizzle test database only in e2e tests.
- Run `pnpm build:shared && pnpm --filter ./apps/api test -- <files>` and report the real result. Never mark a test passing without running it.
</rules>
