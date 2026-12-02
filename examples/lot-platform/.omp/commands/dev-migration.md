---
description: Change the Drizzle schema, generate the migration and review it for data loss and lock risks
argument-hint: <schema change>
---

Change: $ARGUMENTS

1. Edit `apps/api/src/db/schema.ts` only.
2. `pnpm --filter ./apps/api db:generate`; never edit generated SQL by hand except to split a dangerous step.
3. Review the new file in `apps/api/drizzle/`: dropped columns or constraints, rewrites of large tables, missing defaults on NOT NULL, index creation without CONCURRENTLY on hot tables.
4. `pnpm --filter ./apps/api db:migrate` on the local database, then the related tests.
