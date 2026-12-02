---
description: Find the riskiest modules without real tests and write Jest specs for their invariants
argument-hint: '[module, e.g. orders]'
---

1. From the codeqa report pick the high-risk files with `has_test = false` or with placeholder specs ("should be defined"). Limit to `$ARGUMENTS` if given.
2. Load `project-domain` and `project-conventions`. For each file list the invariants (OpenSpec scenarios in `openspec/specs` are the source of truth).
3. Write specs next to the code (`*.spec.ts`) that exercise one scenario each; mock only infrastructure (DRIZZLE, cache, queues).
4. Run the tests; report which pass, which fail because of a real defect (do not fix production code here – report it).
