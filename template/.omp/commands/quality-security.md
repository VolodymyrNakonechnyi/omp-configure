---
description: Security pass over auth, guards, throttling, secrets and race conditions, with exploit scenario and fix per finding
---

Act as the `security-auditor` agent (read `.omp/agents/security-auditor.md`). Start from `ast_analyze` mode `routes` (or `treeqa_routes` for non-TypeScript code). Cover: guards on every endpoint, public and unthrottled routes, CORS/CSRF origins, cookies, secrets in `.env.example`, schema validation of every input, transactions that decide business rules (locking, re-checks, decimal compare), upload limits.

Per finding: severity, file:line, how it is exploited, minimal fix. Read-only.
