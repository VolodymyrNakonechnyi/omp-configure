---
description: New @SkipThrottle() – rate limiting must stay on, especially on bidding and auth routes
condition:
  - '@SkipThrottle\('
scope:
  - 'tool:edit(apps/api/**/*.ts)'
  - 'tool:write(apps/api/**/*.ts)'
---

`@SkipThrottle()` disables the Redis-backed throttler. On `LotsController` it already lets a script place unlimited bids (open finding). Do not add new ones; if a route needs a different limit, use `@Throttle({ default: { limit, ttl } })` and explain why in the PR.
