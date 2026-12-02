---
description: Fill the local database with demo users, categories, lots in every moderation state and bids
---

Run `pnpm --filter ./apps/api db:seed` (users) and `pnpm db:seed:demo` (categories, lots, bids). The demo script is idempotent: it skips rows that already exist. Print a table of the seeded lots with status and seller.
