---
name: ui-verification
description: How to run Lot-Platform locally with demo data and verify the client and admin apps in a real browser through the chrome-devtools MCP server – ports, demo accounts, seed commands, flows to click through and where screenshots go. Load before checking UI changes, taking screenshots or reproducing a UI bug.
---

# UI verification

## Run

```bash
pnpm db:up && pnpm --filter ./apps/api db:migrate
pnpm --filter ./apps/api db:seed && pnpm db:seed:demo
pnpm build:shared
pnpm dev:api      # http://localhost:3000 (Swagger: /docs)
pnpm dev:client   # http://localhost:5173
pnpm dev:admin    # http://localhost:5174
```

The API needs `WEB_ORIGIN=http://localhost:5173` and `ADMIN_ORIGIN=http://localhost:5174` in `apps/api/.env`, and non-empty `GOOGLE_CLIENT_ID/SECRET` (any placeholder works locally).

## Storage

Lot images live in MinIO, bucket `lot-images` with anonymous read. On the author's machine MinIO runs as a systemd service with TLS on https://localhost:9000 (console :9001); otherwise `docker compose up minio` starts one on the same ports. `apps/api/.env` needs `S3_ENDPOINT=https://localhost:9000`, the MinIO access keys and `CDN_BASE_URL=https://localhost:9000/lot-images`. Check an upload: `POST /uploads/lot-images` → PUT the file to `uploadUrl` with the returned headers → GET `publicUrl` returns 200.

## Demo accounts

Password: `SEED_PASSWORD` from `apps/api/.env`.

| User              | Role      | Use for                                                     |
| ----------------- | --------- | ----------------------------------------------------------- |
| vova@example.com  | admin     | admin console                                               |
| olena@example.com | moderator | "No access" today (see change allow-moderators-to-moderate) |
| taras@example.com | user      | seller of iPhone and ThinkPad, bidder elsewhere             |
| marta@example.com | user      | seller of Zenit-E and UNR coins                             |
| ihor@example.com  | user      | bidder                                                      |

## Flows

- **Client**: catalog → category chip → lot of another seller → place bid ≥ minimum → price updates; own lot shows "This is your lot"; visitor sees "Sign in to bid".
- **Admin**: sign in → Pending tab → approve → lot moves to Published and appears in the client catalog → block → Blocked tab → unblock.

## Browser

Use the `chrome-devtools` MCP server with one isolated context per app (`isolatedContext: "client"` / `"admin"`), `take_snapshot` for uids, `fill`/`click`, `take_screenshot` with `filePath: docs/design/export/<app>-<page>.png`. A 401 on `/auth/me` in the console is expected for visitors.
