---
description: Add an API endpoint end to end – Zod contract, NestJS route, service, tests, and the client or admin query hook
argument-hint: <METHOD /path> <purpose>
---

Endpoint: $ARGUMENTS

1. Load `nestjs-conventions`, `react-query-conventions`, and `lot-domain` if lots or bids are involved. If behaviour is new, first propose it with `/opsx-propose`.
2. `packages/shared`: request/query/response schemas and types; `pnpm build:shared`.
3. `apps/api`: controller method with `@Body/@Query/@Param({ schema })`, `@ZodSerializerDto`, guards (`@Public`, `@Authenticate`, `AdminGuard`); service method; Drizzle query in `*.queries.ts`.
4. Tests for the service and the guard behaviour.
5. Hook in `apps/client/src/queries.ts` or `apps/admin/src/queries.ts` with a key from the key factory and the right invalidation.
6. `pnpm typecheck && pnpm lint && pnpm test`.
