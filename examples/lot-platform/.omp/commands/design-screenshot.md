---
description: Run the apps, sign in with the demo users and capture real screenshots of every page into docs/design/export
---

Load `ui-verification`. Make sure the database has demo data (`pnpm db:seed:demo`), start the API, client and admin (`/dev-up`), then with the `chrome-devtools` MCP server:

1. client (http://localhost:5173): catalog, a lot page as visitor, sign in as `taras@example.com`, a lot of another seller, place a bid → `client-*.png`;
2. admin (http://localhost:5174): sign in as `vova@example.com`, moderation tabs, categories → `admin-*.png`.

Use isolated browser contexts per app. Save to `docs/design/export/` and list the files.
