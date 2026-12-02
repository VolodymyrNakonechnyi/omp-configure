---
name: ast-analysis
description: Analyze Lot-Platform through its TypeScript syntax tree with astqa – function metrics, the NestJS route table, AST rules with CWE, esquery selectors, and the structural diff of a branch. Load before auditing guards, throttling or money handling, before reviewing a diff, and whenever you would otherwise grep for code structure.
---

# AST analysis with astqa

`tools/astqa` parses every `.ts`/`.tsx` file of `apps/` and `packages/` with `@typescript-eslint/typescript-estree` – the parser ESLint uses for TypeScript – into an ESTree (TSESTree) tree and walks it once. Everything it reports points at a node: file, line, enclosing function.

| Tool (oh-my-pi)              | Shell                         | Gives                                                                        |
| ---------------------------- | ----------------------------- | ---------------------------------------------------------------------------- |
| `ast_analyze` mode `summary` | `pnpm ast analyze`            | metrics, module graph, AST findings; report `.quality/ast.json`              |
| `ast_analyze` mode `routes`  | `pnpm ast routes`             | route table: method, path, auth, guards, throttle, actor                     |
| `ast_analyze` mode `diff`    | `pnpm ast diff --base <ref>`  | route access changes, attention items, new/fixed findings, complexity deltas |
| `ast_query`                  | `pnpm ast query '<selector>'` | every node matching an esquery selector                                      |

## Metrics

- cyclomatic V(G) – counted exactly as ESLint `complexity` (if, ?:, loops, case, catch, `&&`/`||`/`??`, `&&=`…, default parameters, optional chaining); checked against ESLint on all 727 functions of the repo
- cognitive complexity (SonarSource): +1 per branch plus the current nesting, +1 per sequence of like logical operators, `else`/`else if` +1
- nesting depth, lines, parameters, statements; per file SLOC from tokens, explicit `any`, `!`, `as`, `@ts-ignore`
- module graph of value imports (type-only imports ignored): fan-in, fan-out, instability Ce/(Ca+Ce), import cycles (Tarjan)

Thresholds for `complexity/function`: V(G) > 10, cognitive > 15, > 60 lines, > 5 parameters (tests excluded).

## Rules

| Rule                                                                                      | Severity        | What it sees in the tree                                                           |
| ----------------------------------------------------------------------------------------- | --------------- | ---------------------------------------------------------------------------------- |
| `security/sql-raw-interpolation`                                                          | high, CWE-89    | `sql.raw()` with a non-constant argument                                           |
| `api/guarded-route-is-public`                                                             | high, CWE-306   | `@UseGuards` on a route that is `@Public()`                                        |
| `api/mutation-skips-throttle`                                                             | medium, CWE-770 | POST/PUT/PATCH/DELETE under `@SkipThrottle()` (class or method)                    |
| `api/actor-not-forwarded`                                                                 | medium, CWE-284 | role-guarded `/:id/<action>` route that calls the service without `@CurrentUser()` |
| `domain/moderation-without-actor`                                                         | medium, CWE-284 | `approve*/reject*/block*/unblock*` service methods without a user parameter        |
| `domain/money-as-number`                                                                  | medium, CWE-681 | `Number()`, `parseFloat()`, unary `+` on money fields                              |
| `domain/status-write-outside-state`                                                       | medium          | `.set({ status })` outside `changeStatus()`                                        |
| `security/single-role-check`                                                              | low, CWE-285    | guard compares `role` with one `ROLE.*` constant                                   |
| `test/placeholder-spec`                                                                   | low             | `it()` whose body is only `expect(x).toBeDefined()` or empty                       |
| `api/hand-validation-in-controller`, `react/fetch-in-component`, `react/inline-query-key` | low             | the AST versions of the stream rules                                               |

The stream rules in `.omp/rules` stop the model while it types; the AST rules check the whole repository afterwards and know the context – `status-write-outside-state` allows `changeStatus()`, `inline-query-key` also sees `.ts` files.

## Selectors

`ast_query` takes esquery selectors over TSESTree node types, like ESLint `no-restricted-syntax`:

```text
MethodDefinition[key.name=/^(approve|reject)/][value.params.length<2]   moderation actions without an actor
Decorator[expression.callee.name='SkipThrottle']                         throttling switched off
CallExpression[callee.object.name='sql'][callee.property.name='raw']      raw SQL
ClassDeclaration:has(Decorator[expression.callee.name='Controller']) MethodDefinition:not(:has(Decorator[expression.callee.name='UseGuards']))
```

## treeqa – the same for any language

`tools/treeqa` (MCP server `treeqa`, shell `pnpm treeqa`) does the same analysis with tree-sitter for TypeScript, JavaScript, Python, Go, C# and Java: `treeqa_analyze`, `treeqa_routes`, `treeqa_diff` (`base`), `treeqa_query` (`language`, tree-sitter S-expression query). Use it for code that astqa does not parse (scripts, other services) or to cross-check astqa; astqa stays the source for Lot-Platform domain rules. Rules are YAML queries (`tools/treeqa/src/treeqa/rules/builtin.yml`, extra ones via `rules:` in `treeqa.yml`), tested in `tools/treeqa/tests`.

## How to use the results

- An AST finding is evidence of _where_ and _what shape_ – not proof of an exploit. A security finding becomes a blocker only with a concrete scenario (see `quality-gate`).
- `attention` items of the diff mean the change widened access (guards, auth) on a route that still has an open finding – read that route and the service method first.
- If a rule is wrong for a case, say so in the report and propose the rule change in `tools/astqa/src/rules/index.ts` with a test in `tools/astqa/test/rules.test.ts`.
