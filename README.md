# omp-configure

A reusable AI agent team for code quality work, for [oh-my-pi](https://github.com/can1357/oh-my-pi) and Claude Code. The agents decide from measured facts: three analyzers give them metrics, findings with file and line, an HTTP route table and the structural diff of a branch; the quality gate turns that into `pass`, `pass-with-actions` or `block`.

The setup was built and used on [lot-platform](examples/lot-platform), an online auction (NestJS, React, OpenSpec), where the agents specified, implemented and reviewed a full change.

## What is inside

```
template/              copied into your project
  .omp/
    agents/            quality-lead, architect, security-auditor, test-engineer, code-reviewer, spec-steward
    skills/            ast-analysis, codeqa-analyze, quality-gate, spec-driven-flow, ai-toolchain, openspec-*,
                       project-domain and project-conventions (stubs you fill in)
    commands/          /quality-*, /spec-*, /ai-*, /opsx-*, /dev-commit
    hooks/             block secrets, generated paths, pushes to main, --no-verify; format edited files
    tools/             project_status, codeqa_analyze, ast_analyze, ast_query, quality_review
    mcp.json           context7, chrome-devtools, treeqa
    RULES.md           always-on rules
    review.json        test directory and scanned directories for `pnpm review`
    protected-paths.txt  generated paths agents must not edit
  scripts/ai/          lint .omp, write docs/ai/CATALOG.md, generate the Claude Code layer, status
  scripts/review/      evidence for a change: scenarios ↔ tests, tasks, typecheck, lint, tests vs base, analyzer deltas
  scripts/quality/     codeqa wrapper
  scripts/treeqa.sh    treeqa runner (creates its own venv)
  .github/workflows/   ai-check
  package.additions.json  scripts and devDependencies merged into package.json
tools/
  astqa/               TypeScript AST analyzer on typescript-estree (the ESLint parser): metrics equal to ESLint
                       complexity, esquery rules with CWE, NestJS routes, module graph, structural diff
  treeqa/              the same for 7 languages on tree-sitter (TS, TSX, JS, Python, Go, C#, Java),
                       routes for NestJS, ASP.NET Core, Spring, FastAPI/Flask and Go; MCP server
  codeqa/              repository-level analyzer: complexity, style, security, tests, duplication, history,
                       risk per file, grade A–E
examples/lot-platform/ the full configuration of the reference project: domain skills, stream rules,
                       UI agents (Pencil), dev and design commands, AGENTS.md, treeqa.yml, codeqa.yaml
install.sh
```

## Install into a project

Requirements: git, Node 24+, pnpm, Python 3.10+, [oh-my-pi](https://github.com/can1357/oh-my-pi) and/or Claude Code, [OpenSpec](https://github.com/Fission-AI/OpenSpec) for the spec workflow.

```bash
git clone https://github.com/VolodymyrNakonechnyi/omp-configure.git
./omp-configure/install.sh ../my-project                      # template + astqa + treeqa
./omp-configure/install.sh ../my-project --tools treeqa       # not a TypeScript project
./omp-configure/install.sh ../my-project --example lot-platform  # the full reference setup
```

Then in the project:

1. Fill `AGENTS.md` (a skeleton is copied if there is none), `.omp/skills/project-domain` (entities, states, invariants) and `.omp/skills/project-conventions` (layout, validation, tests). Agents load both before touching code.
2. Set `.omp/review.json` (`testDir`, `scan`) and `.omp/protected-paths.txt`.
3. TypeScript: add `tools/astqa` to `pnpm-workspace.yaml`, run `pnpm install`, and put the source scope and import aliases in `astqa.json`:
   ```json
   { "scope": "^src/.*\\.tsx?$", "aliases": { "@app/shared": "packages/shared/src/index.ts" } }
   ```
   Other languages: describe the project in `treeqa.yml` (see `tools/treeqa/README.md`).
4. `pnpm install`, then `pnpm exec openspec init --tools none .` if the project has no `openspec/` yet.
5. `pnpm ai:fix` – checks `.omp`, writes `docs/ai/CATALOG.md`, generates `CLAUDE.md`, `.claude/` and `.mcp.json` for Claude Code.

## Use

```bash
omp "Run the quality-lead agent on the current branch"   # whole team: measure, delegate, decide, report
pnpm ast analyze | routes | diff --base main             # astqa
pnpm treeqa analyze | routes | diff --base main          # treeqa, any of the 7 languages
pnpm quality                                             # codeqa, report in .quality/
pnpm review <openspec-change> --base main                # evidence for a change, then /quality-change
```

In Claude Code the same skills, commands and agents come from the generated `.claude/`; the analyzers are custom tools in oh-my-pi and shell commands or the `treeqa` MCP server in Claude Code.

## How the team works

`quality-lead` runs `codeqa_analyze` and `ast_analyze`, sends critical files and every security finding to `security-auditor`, untested risky files to `test-engineer`, structural hot spots to `architect`, the diff to `code-reviewer`, and behaviour findings to `spec-steward`, who turns them into OpenSpec changes. A claim without evidence (metric, file:line, failing test) is not an action. The `quality-gate` skill makes the decision; agents never push to `main` or merge.

## Validation

- astqa: cyclomatic and cognitive complexity equal to ESLint for 802 of 802 functions of lot-platform; rules checked on 27 seeded defects.
- treeqa: equal to astqa on lot-platform (802/802); against lizard on the RealWorld implementations – Go 292/292, Java 84/88 (88 within ±1), C# 84/104 (100 within ±1), Python 130/173 (142 within ±1); the full route table recovered in all four.
- Tests: `pnpm ast:test`, `pnpm treeqa:test`, `pytest tools/codeqa/tests`.

## Limits

`pnpm review` runs Jest; other test runners need a change in `scripts/review/review.mjs`. astqa reads TypeScript only and its domain rules come from lot-platform (money as number, status outside the state machine, actor not forwarded) – keep, adapt or drop them in `tools/astqa/src/rules/index.ts`. treeqa infers auth from guard, middleware and dependency names and does not read central security configuration.
