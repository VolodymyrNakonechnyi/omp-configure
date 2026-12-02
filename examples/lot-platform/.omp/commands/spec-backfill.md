---
description: Write or refresh an OpenSpec capability spec from the behaviour the code implements today
argument-hint: <capability-name> [paths]
---

Capability: $ARGUMENTS

1. Read the controllers, services, schemas in `packages/shared` and the UI that implement the capability.
2. Write `openspec/specs/<capability>/spec.md`: Purpose (2–3 sentences), then one `### Requirement:` per rule with SHALL/MUST and at least one `#### Scenario:` (WHEN/THEN) using real routes, statuses and messages.
3. Where the code contradicts an obvious intent (a bug), specify the intent and list the gap at the end of your answer as a candidate for `/spec-from-finding`.
4. `openspec validate --specs --strict`.
