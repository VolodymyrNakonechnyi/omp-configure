---
description: Scaffold a new project skill from a name and purpose, grounded in the code, then lint and sync it
argument-hint: <kebab-name> <what it teaches and when to load it>
---

Create the skill described by: $ARGUMENTS

1. Load the `ai-toolchain` skill for the authoring rules.
2. Check `docs/ai/CATALOG.md`; if an existing skill already covers most of it, extend that skill instead and stop.
3. Read the code the skill is about. Every rule, path, command and name in the skill must be verified in the repository – quote file paths.
4. Write `.omp/skills/<name>/SKILL.md`: frontmatter `name` (equals the folder) and `description` (what + when, one or two sentences); body with sections for the rules, the commands, and the pitfalls. Put long reference tables in `references/*.md` next to it and link them.
5. Run `pnpm ai:fix` and fix lint problems.
6. Add the skill to the table in `AGENTS.md` if agents should know about it by default.
