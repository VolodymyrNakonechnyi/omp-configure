# <Project> – guide for coding agents

One paragraph: what the product does and for whom.

## Stack

| Part | Path | Tech |
| ---- | ---- | ---- |
|      |      |      |

## Commands

```bash
pnpm install
pnpm typecheck
pnpm lint
pnpm test
pnpm quality                 # codeqa: grade, risky files, actions
pnpm ast analyze             # astqa (TypeScript): metrics, rules, routes, module graph
pnpm treeqa analyze          # treeqa (any of 7 languages)
pnpm review <change> --base main
```

Commits follow Conventional Commits. Never bypass hooks.

## Architecture rules

- Module boundaries, where state changes happen, how side effects leave the request, where validation lives. Details in the `project-domain` and `project-conventions` skills.

## Agent team

All AI configuration lives in `.omp/`; after changing it run `pnpm ai:fix`. Start the team with `omp "Run the quality-lead agent on the current branch"`. Agents propose; a human merges. No agent pushes to `main`.

## Specs (OpenSpec)

Behaviour is specified in `openspec/specs/<capability>/spec.md`; changes go through `openspec/changes/<name>/` with `/opsx-propose`, `/opsx-apply`, `/opsx-archive`. Every change ends with `pnpm review <change>` and `/quality-change <change> <base>`.
