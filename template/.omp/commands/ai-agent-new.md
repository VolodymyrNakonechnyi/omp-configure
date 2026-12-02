---
description: Add an oh-my-pi team agent with tools, spawns and a typed output
argument-hint: <agent-name> <responsibility>
---

Create the agent: $ARGUMENTS

1. Read `.omp/agents/quality-lead.md` and one specialist for the house style.
2. Write `.omp/agents/<name>.md`: `name`, `description` (role + when to use), `tools` (read-only agents: read, find, grep, glob), `spawns` (usually `scout`), `model: ['@slow']` for judgement-heavy work or `['@task']` otherwise, `thinkingLevel`, and an `output` schema with the fields the coordinator will merge.
3. Body: scope, skills to load first, step-by-step workflow, what "done" means, what it must never do.
4. If the quality-lead should delegate to it, add it to `spawns` and to the routing list in quality-lead.
5. `pnpm ai:fix` and check the agent appears in `docs/ai/CATALOG.md`.
