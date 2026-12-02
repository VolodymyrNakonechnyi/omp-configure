---
description: Inline TanStack Query key array in a component – use the key factory so invalidation reaches every variant
condition:
  - 'queryKey:\s*\['
scope:
  - 'tool:edit(apps/client/src/**/*.tsx)'
  - 'tool:write(apps/client/src/**/*.tsx)'
  - 'tool:edit(apps/admin/src/**/*.tsx)'
  - 'tool:write(apps/admin/src/**/*.tsx)'
---

Keys live in `keys` (client) and `adminKeys` (admin) in `src/queries.ts`. Hierarchical keys let `invalidateQueries({ queryKey: keys.allCatalog })` refresh every category filter after a bid; an inline `['lots', id]` in a component silently drifts from them.
