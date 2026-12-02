# Lot-Platform – guide for coding agents

Online auction platform: sellers publish lots, buyers place bids, moderators approve or block lots, the outbid bidder gets an e-mail.

## Stack

| Part      | Path                                 | Tech                                                                                                                                                                                  |
| --------- | ------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| API       | `apps/api`                           | NestJS 12 on Fastify, Drizzle ORM + PostgreSQL, BullMQ + Redis (queues, cache, throttling), `@nestjs/authentication` (password, magic link, OIDC, MFA, sessions, JWT), `@nestjs/mail` |
| Client    | `apps/client`                        | buyer and seller app (port 5173): catalog, lot page, bidding, sign-in; React 19, Vite 8, TanStack Query, Zod, oxlint                                                                  |
| Admin     | `apps/admin`                         | moderation and categories (port 5174, `ADMIN_ORIGIN`); same stack, admin role only                                                                                                    |
| Contracts | `packages/shared` (`@app/contracts`) | Zod schemas, enums (`LOT_STATUS`, `ROLE`), DTO types shared by API and web                                                                                                            |
| Infra     | `docker-compose.yml`                 | Postgres, Mailpit, MinIO (lot images, bucket `lot-images`); Redis runs on the host                                                                                                    |

## Commands

```bash
pnpm install
pnpm db:up                  # postgres + mailpit + minio
pnpm build:shared           # always before API/web typecheck
pnpm dev:client             # http://localhost:5173
pnpm dev:admin              # http://localhost:5174
pnpm typecheck
pnpm lint
pnpm test                   # jest (api)
pnpm --filter ./apps/api test:e2e
pnpm --filter ./apps/api db:generate   # after schema.ts changes
pnpm ast analyze            # AST analysis (tools/astqa): metrics, rules, module graph
pnpm ast routes             # NestJS route table: auth, guards, throttle, actor
pnpm ast diff --base agents # structural diff of the branch
pnpm ast:test
pnpm treeqa analyze|routes|diff --base agents   # tools/treeqa: the same analysis for any of 7 languages (tree-sitter)
pnpm treeqa:test
```

Commits follow Conventional Commits (`commitlint`), `husky` runs `lint-staged` and `pnpm typecheck` on pre-commit. Never bypass hooks.

## Architecture rules

- One NestJS module per bounded context: `auth`, `user`, `lots`, `categories`, `storage`, `queue`, `mail`, `db`.
- Lot lifecycle is the State pattern in `apps/api/src/lots/state`: `LotContext` delegates to one state class per `LOT_STATUS`. A new transition is a method on every state; forbidden transitions throw `ConflictException`. Status changes go through `LotStatusStore.changeStatus(id, from, to)`, which is a compare-and-set (`WHERE status = from`).
- Side effects (mail, notifications) leave the request path through `EventEmitter2` events → BullMQ producers → processors (`*.listener.ts`, `*-queue.producer.ts`, `*.processor.ts`).
- Input and output validation lives in `packages/shared` Zod schemas; the API uses `nestjs-zod` pipes and the serializer interceptor. Do not validate by hand in controllers.
- Money (`startPrice`, `minBidStep`, `bids.amount`) is `numeric` in Postgres and a string in TypeScript.
- Lot images: the browser asks `POST /uploads/lot-images` for a presigned PUT URL (`apps/api/src/storage`), uploads straight to S3/MinIO and stores the returned `publicUrl` (under `CDN_BASE_URL`) in `images[].url`. The API never proxies file bytes.

## Agent team (oh-my-pi)

All AI configuration lives in `.omp/`: agents, skills, slash commands, stream rules, `RULES.md`, hooks, custom tools and `mcp.json` (Pencil, context7, chrome-devtools, treeqa). Start the team with:

```bash
omp "Run the quality-lead agent on the current branch"
```

| Agent               | Role                                                                                                                                                            |
| ------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `quality-lead`      | coordinator and decision agent: runs `codeqa_analyze` and `ast_analyze`, assigns work, merges findings, applies `quality-gate`, writes `docs/quality/REPORT.md` |
| `architect`         | module boundaries, state machine, queues; keeps `docs/design/architecture.pen` in sync                                                                          |
| `security-auditor`  | auth, guards, throttling, secrets, uploads, bidding races (read-only)                                                                                           |
| `test-engineer`     | writes and runs Jest specs for the riskiest modules without tests                                                                                               |
| `code-reviewer`     | reviews a diff against this guide and the `lot-domain` invariants (read-only)                                                                                   |
| `ui-designer`       | Pencil frames in `docs/design/{client,admin}.pen`, checks the apps against them                                                                                 |
| `frontend-engineer` | implements and fixes `apps/client` and `apps/admin`, verifies in the browser                                                                                    |
| `spec-steward`      | turns findings into OpenSpec changes, checks scenarios are implemented and tested                                                                               |

Skills (`.omp/skills`): `codeqa-analyze`, `ast-analysis`, `quality-gate`, `lot-domain`, `nestjs-conventions`, `react-query-conventions`, `pencil-design`, `spec-driven-flow`, `ui-verification`, `ai-toolchain`, plus the OpenSpec skills (`openspec-*`). Custom tools: `project_status`, `codeqa_analyze`, `ast_analyze`, `ast_query`, `quality_review`.

`tools/astqa` is the AST analyzer behind `ast_analyze` and `ast_query`: it parses TypeScript with `@typescript-eslint/typescript-estree` (the ESLint parser), measures functions (cyclomatic as ESLint `complexity`, cognitive), builds the route table and module graph, runs ESLint-style selector rules with CWE, and diffs a branch structurally. `tools/treeqa` is its language-independent version (Python, tree-sitter): TypeScript, JavaScript, Python, Go, C#, Java; metrics, YAML query rules, routes for NestJS/ASP.NET/Spring/FastAPI/Go and the structural diff, exposed to agents as the `treeqa` MCP server; config in `treeqa.yml`. See the `ast-analysis` skill. Hooks block secrets, generated files, pushes to `main` and `--no-verify`, and format edited files.

Agents propose; a human merges. No agent pushes to `main`.

## Specs (OpenSpec)

Behaviour is specified in `openspec/specs/<capability>/spec.md`; changes go through `openspec/changes/<name>/` (proposal, design, tasks, spec deltas) with `/opsx-propose`, `/opsx-apply`, `/opsx-archive`. See the `spec-driven-flow` skill.

## Reviewing a change

Every OpenSpec change ends with a quality review that ties everything together:

```bash
pnpm review <change> --base <branch>   # evidence: scenarios ↔ tests, tasks, typecheck, lint, tests vs base, codeqa delta, astqa diff, rule hits
```

then `/quality-change <change> <branch>` – `quality-lead` adds `code-reviewer`, `security-auditor` and `spec-steward` findings and the final verdict to `docs/quality/reviews/<change>/REVIEW.md`. Rules: the `quality-gate` skill. Test names quote scenario titles so coverage is checked automatically.

## Slash commands

`ai-*` (lint, catalog, skill-new, skill-harvest, skill-eval, rule-new, agent-new, doctor, pack), `quality-*` (analyze, gate, review, tests-gap, security), `spec-*` (status, from-finding, backfill, verify), `design-*` (build, screen, sync-ui, screenshot), `dev-*` (up, seed-demo, endpoint, migration, commit), `opsx-*` (OpenSpec). After changing anything in `.omp/` run `pnpm ai:fix`; `pnpm ai:check` runs in pre-commit. Full list: `docs/ai/CATALOG.md`; authoring rules: the `ai-toolchain` skill.
