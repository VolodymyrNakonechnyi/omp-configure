---
description: Rebuild docs/ai/CATALOG.md and answer which skill, agent, command or rule fits a task
argument-hint: '[task description]'
---

Run `pnpm ai:catalog`, read `docs/ai/CATALOG.md`.

If a task is given ("$ARGUMENTS"), recommend at most three entries from the catalog that fit it – skill to load, command to run, agent to delegate to – each with one sentence why. If nothing fits, say so and suggest `/ai-skill-new`.
