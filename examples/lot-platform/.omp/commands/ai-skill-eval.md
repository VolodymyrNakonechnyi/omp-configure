---
description: Evaluate one skill – does its description trigger on the right prompts and are its facts still true in the code
argument-hint: <skill-name>
---

Evaluate `.omp/skills/$ARGUMENTS/SKILL.md`.

1. **Triggering.** Write 5 prompts that should load the skill and 3 near-misses that should not. For each, judge from the description alone whether an agent would load it. Report the misses.
2. **Facts.** For every path, symbol, command and rule the skill states, check it against the repository (grep, read). List each stale fact with the current truth.
3. **Overlap.** Compare with the other skills in `docs/ai/CATALOG.md`; name duplicated guidance.
4. Output a score card (triggering x/8, stale facts, overlaps) and a patch suggestion. Do not edit the skill unless asked.
