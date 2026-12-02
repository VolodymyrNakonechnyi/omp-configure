---
description: Turn a forbidden code pattern into an oh-my-pi stream rule and prove it with omp ttsr test
argument-hint: <pattern to forbid and the fix to suggest>
---

Create a rule for: $ARGUMENTS

1. Load the `ai-toolchain` skill (section "Rules").
2. Write `.omp/rules/<kebab-name>.md` with frontmatter `description`, `condition` (list of regexes) or `astCondition`, and `scope` such as `tool:edit(apps/api/**/*.ts)` and `tool:write(apps/api/**/*.ts)`. The body tells the agent what to do instead, with a short correct example.
3. Prove it: `omp ttsr test --rule .omp/rules/<name>.md --source tool --path <file> '<bad snippet>'` must trigger, and the same with the good snippet must not.
4. Run `omp ttsr scan -r .omp/rules/<name>.md apps packages` and report existing violations.
5. `pnpm ai:fix`.
