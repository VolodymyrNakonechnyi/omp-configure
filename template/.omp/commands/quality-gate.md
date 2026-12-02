---
description: Decide pass, pass-with-actions or block for the current branch against main using the quality-gate rules
---

Load `quality-gate` and `codeqa-analyze`.

1. `pnpm typecheck`, `pnpm lint`, `pnpm test` – record failures (compare with the known baseline in the quality-gate skill).
2. codeqa on the branch; compare grade and critical/high files with main.
3. `git diff main...HEAD --stat` – touched areas; load `project-domain` if business logic changed.
4. Apply the gate rules and answer with the verdict, the reason in two sentences, and the ordered action list (owner, files, evidence).
