---
description: Lot status written directly with update().set({ status }) – go through LotContext and changeStatus
condition:
  - '\.set\(\s*\{[^}]*\bstatus\s*:'
scope:
  - 'tool:edit(apps/api/src/**/*.ts)'
  - 'tool:write(apps/api/src/**/*.ts)'
---

Lot statuses change only through the State pattern: load `LotContext.load(id, store)` and call the action (`submit`, `approve`, `block` …). The state class decides whether the transition is allowed and calls `LotStatusStore.changeStatus(id, from, to)`, a compare-and-set (`WHERE status = from`) that makes concurrent actions safe. A direct `.set({ status })` skips both checks.
