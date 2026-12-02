---
name: ai-toolchain
description: How the oh-my-pi setup of the project is organised – agents, skills, slash commands, stream rules, RULES.md, hooks, custom tools and MCP servers under .omp/, OpenSpec under openspec/, and the pnpm ai:* commands that lint, catalogue and pack them. Load before creating or editing anything under .omp or openspec.
---

# oh-my-pi toolchain

Everything lives in `.omp/`. No other tool directories (`.claude`, `.cursor`, `.agents`, `.codex`, `.mcp.json`) – `pnpm ai:lint` fails if one appears.

| What                | Where                                                                                                               | Loaded as                                               |
| ------------------- | ------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------- |
| Team agents         | `.omp/agents/<name>.md`                                                                                             | task agents (`task` tool, `spawns`)                     |
| Skills              | `.omp/skills/<name>/SKILL.md`                                                                                       | skills; the description decides when an agent loads one |
| Slash commands      | `.omp/commands/<namespace>-<name>.md`                                                                               | `/<namespace>-<name>`; `$ARGUMENTS`, `$1`… substituted  |
| Stream rules (TTSR) | `.omp/rules/<name>.md`                                                                                              | injected when the model writes a matching pattern       |
| Sticky rules        | `.omp/RULES.md`                                                                                                     | always-apply rule on every turn                         |
| Hooks               | `.omp/hooks/pre/*.ts` (`tool_call`), `.omp/hooks/post/*.ts` (`tool_result`); shared logic in `.omp/hooks/policy.ts` | extension modules                                       |
| Custom tools        | `.omp/tools/<name>/index.ts`                                                                                        | model-callable tools                                    |
| MCP servers         | `.omp/mcp.json`                                                                                                     | MCP tools (`context7`, `chrome-devtools`, `treeqa`)     |
| Project guide       | `AGENTS.md` (root)                                                                                                  | context file                                            |
| Specs               | `openspec/specs`, `openspec/changes`                                                                                | `/opsx-*` commands, `openspec` CLI                      |

OpenSpec owns `.omp/skills/openspec-*` and `.omp/commands/opsx-*`; refresh them with `pnpm exec openspec update`, never by hand.

## Commands

```bash
pnpm ai:lint      # frontmatter, names, descriptions, spawns, tools, regexes, hook/tool exports, pinned MCP versions, foreign dirs
pnpm ai:fix       # lint + regenerate docs/ai/CATALOG.md
pnpm ai:check     # lint + catalog up to date + openspec validate + `omp ttsr list` loads every rule (pre-commit, CI with --no-omp)
pnpm ai:pack      # dist/ai/omp-config.tar.gz – the whole .omp folder
pnpm ai:rules     # omp ttsr scan apps packages
```

## Authoring

- **Agent**: `name` (= file name), `description` (role + when to use), `tools` (omit for all; read-only agents: read, find, grep, glob), `spawns` (team agents or `scout`), `model` (`'@slow'` for judgement, `'@task'` for implementation), `thinkingLevel`, `output` schema with the fields the coordinator merges. If `quality-lead` should route to it, add it to its `spawns` and routing list.
- **Skill**: folder = `name`; description says what it covers and when to load it. Body: rules with real file paths, commands, pitfalls – verify every fact in the code. Long tables go to `references/*.md` and are linked.
- **Command**: `description`, `argument-hint` whenever the body uses `$ARGUMENTS`/`$1`; refer to other commands as `/namespace-name` (lint checks they exist). `side: true` runs it as a side question.
- **Stream rule**: `description`, `condition` (regex list) or `astCondition`, `scope` like `tool:edit(src/**/*.ts)` / `tool:write(...)`; the body says what to write instead. Prove it: `omp ttsr test --rule .omp/rules/<name>.md --source tool --path <file> '<bad snippet>'` triggers, the good snippet does not.
- **Hook**: default-export `function (pi) { pi.on('tool_call', async (event, ctx) => …) }`; return `{ block: true, reason }` to stop a call. Put the decision in `policy.ts` as a pure function so it can be tested without omp.
- **Custom tool**: default-export a factory `(pi) => ({ name: 'snake_case', label, description, parameters: pi.zod.object({…}), execute })`; use `pi.exec` with `{ cwd: pi.cwd, signal }`.
- **MCP server**: pin npm packages to an exact version at least two weeks old.

## Current hooks and tools

| Name                   | Kind                      | Does                                                                                                                                                                                             |
| ---------------------- | ------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `pre/protect-paths.ts` | tool_call (edit, write)   | blocks `.env*` except `.env.example`, paths in `.omp/protected-paths.txt`, lockfiles, `docs/ai/CATALOG.md`                                                                                                     |
| `pre/guard-bash.ts`    | tool_call (bash)          | blocks pushes to `main`, `--force`, `--no-verify`, `git reset --hard`, `git clean -f`, `rm -r` outside dist/node_modules/coverage/.cache, printing `.env`, touching another project's containers |
| `post/format.ts`       | tool_result (edit, write) | prettier on the edited files                                                                                                                                                                     |
| `project_status`       | tool                      | branch, uncommitted files, codeqa grade, AI setup consistency, open OpenSpec changes                                                                                                             |
| `codeqa_analyze`       | tool                      | runs codeqa (`scripts/quality/analyze.sh`), returns grade, riskiest files, security findings, untested modules                                                                                   |
| `quality_review`       | tool                      | runs `pnpm review <change> --base <branch>`, returns the evidence verdict, blockers and actions                                                                                                  |

Test the hook policy without omp: import `checkPath` / `checkBash` from `.omp/hooks/policy.ts` with `node` (type stripping) and assert the verdicts.
