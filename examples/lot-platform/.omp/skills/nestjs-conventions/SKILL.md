---
name: nestjs-conventions
description: Code conventions of the Lot-Platform API and shared contracts – module layout, Drizzle usage, validation with Zod, events and BullMQ queues, errors, caching, tests. Load before writing or reviewing code in apps/api or packages/shared.
---

# NestJS conventions in Lot-Platform

## Layout of a module (`apps/api/src/<context>`)

```
<context>.module.ts        providers, imports, BullModule.registerQueue
<context>.controller.ts    thin: guards, decorators, DTO in, service call out
<context>.service.ts       business logic, transactions
<context>.queries.ts       prepared Drizzle queries reused on hot paths
dto/                       createZodDto wrappers over @app/contracts schemas
queue/                     *.events.ts, *.listener.ts, *-queue.producer.ts, *.processor.ts
state/                     State pattern (lots only)
*.spec.ts                  unit tests next to the code
```

## Rules

- Validation: request and response shapes come from Zod schemas in `packages/shared/src/schemas`; controllers use DTO classes from `dto/`, global `StandardSchemaValidationPipe` and `ZodSerializerInterceptor` do the rest.
- Database: inject `@Inject(DRIZZLE) db: Database`; multi-step writes run in `db.transaction(async (tx) => …)`; row locks with `.for('update')`; map Postgres errors through `src/db/errors.ts` (`isForeignKeyViolation` and friends) to `ConflictException`, never leak driver errors.
- Schema changes: edit `src/db/schema.ts`, then `pnpm --filter ./apps/api db:generate`; commit the migration in `apps/api/drizzle`.
- Side effects: emit a domain event (`EventEmitter2`), a listener enqueues a BullMQ job, a processor does the work. No mail or HTTP calls inside transactions or request handlers.
- Caching: keys and TTLs only from `src/common/cache.ts`; every write that changes a cached entity deletes its key (`CACHE_KEYS.lotDetails(id)`).
- Errors: throw Nest HTTP exceptions with a human-readable message; `HttpExceptionFilter` formats them.
- Config: read through `ConfigService<AppConfig, true>`; new variables go to `config/env.schema.ts` and `.env.example`.
- Tests: Jest with `--experimental-vm-modules`; mock collaborators with plain objects; e2e tests in `apps/api/test` use a real database from `docker-compose.yml`.
- Commits: Conventional Commits; pre-commit runs lint-staged and typecheck.
