---
description: Security pass over auth, guards, throttling, secrets and bidding races, with exploit scenario and fix per finding
---

Act as the `security-auditor` agent (read `.omp/agents/security-auditor.md`). Cover: guards on every controller method, `@Public`/`@SkipThrottle` usage, CORS/CSRF origins (`WEB_ORIGIN`, `ADMIN_ORIGIN`), cookies, secrets in `.env.example`, Zod validation of every input, bidding transaction (`FOR UPDATE`, status/date re-check, decimal compare), S3 upload limits.

Per finding: severity, file:line, how it is exploited, minimal fix. Read-only.
