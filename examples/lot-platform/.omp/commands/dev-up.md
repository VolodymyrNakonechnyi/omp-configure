---
description: Start Postgres, Redis and Mailpit, migrate, then run the API, client and admin dev servers
---

1. `pnpm db:up`, then `pnpm --filter ./apps/api db:migrate`.
2. `pnpm build:shared`.
3. In the background: `pnpm dev:api`, `pnpm dev:client`, `pnpm dev:admin`.
4. Wait until http://localhost:3000, :5173 and :5174 answer; print the URLs and the demo accounts from the `ui-verification` skill.
