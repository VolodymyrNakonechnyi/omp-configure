---
description: Turn a quality, security or review finding into an OpenSpec change proposal with spec deltas and tasks
argument-hint: <finding text or file:line>
---

Finding: $ARGUMENTS

1. Load `spec-driven-flow`. Locate the code and the capability in `openspec/specs` the finding violates or misses.
2. Create `openspec/changes/<verb-noun>/` with `proposal.md` (why with evidence, what changes, non-goals, impact), `design.md`, `tasks.md` (one commit per task, verification at the end) and `specs/<capability>/spec.md` deltas (ADDED/MODIFIED/REMOVED; a MODIFIED requirement repeats all its scenarios).
3. `openspec validate <change> --strict` until it passes.
4. Planning only – do not touch application code.
