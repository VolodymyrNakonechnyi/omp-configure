# treeqa

Language-independent AST analysis for code review agents. treeqa parses source files with [tree-sitter](https://tree-sitter.github.io/tree-sitter/) and gives the same facts for every supported language:

- function metrics: cyclomatic complexity counted like the ESLint `complexity` rule, cognitive complexity (Campbell), nesting, lines, parameters;
- module graph: fan-in, fan-out, instability, import cycles (Tarjan);
- HTTP route table: method, path, handler, auth (`public`, `authenticated`, `role`, `unknown`), guards, roles – for NestJS, ASP.NET Core (controllers and minimal APIs), Spring, FastAPI/Flask and Go routers (gin, echo, chi);
- rule findings with CWE: tree-sitter queries in YAML, so a new rule needs no code;
- structural diff against a base branch: changed routes, an attention list (mutating routes whose access rules changed or weakened), new and fixed findings, complexity changes.

Languages: TypeScript, TSX, JavaScript, Python, Go, C#, Java. Only `src/treeqa/languages.py` knows grammar node names; metrics, rules, routes and diff are shared.

`tools/astqa` stays the TypeScript analyzer with Lot-Platform domain rules (actor not forwarded, money as number, status outside the state machine). treeqa is the general one.

## Use

```bash
pnpm treeqa analyze                    # creates tools/treeqa/.venv on first run
pnpm treeqa routes
pnpm treeqa diff --base agents
pnpm treeqa query python '(call function: (identifier) @f)'
pnpm treeqa:test
```

Any project: `pip install -e tools/treeqa` and `treeqa --root <project> analyze`.

Agents get it as the `treeqa` MCP server (`.omp/mcp.json` → `.mcp.json`) with tools `treeqa_analyze`, `treeqa_routes`, `treeqa_diff`, `treeqa_query`.

## Configuration – `treeqa.yml`

```yaml
include: '^(apps|packages)/[^/]+/(src|test)/' # regex over repo paths
exclude: 'generated'
rules: [tools/treeqa-rules] # extra YAML rule files or directories
builtin_rules: true
routes:
  default_auth: # when a route has no auth marker
    nest: authenticated # a global guard is registered
aliases:
  '@app/contracts': packages/shared/src/index.ts
thresholds: { cyclomatic: 10, cognitive: 15, lines: 60, params: 5 }
```

## Rules

```yaml
- id: reliability/empty-catch
  severity: low
  cwe: CWE-390
  message: an exception is caught and silently dropped
  fix: handle, log or rethrow the error
  where:
    empty: [block] # filters: text, not_text (regex per capture), empty
  queries:
    typescript: |
      (catch_clause body: (statement_block) @block) @report
    java: |
      (catch_clause body: (block) @block) @report
```

`@report` marks the reported node; `{capture}` in the message is replaced by the captured text. Query rules skip test files unless `tests: true`. Built-in rules: `src/treeqa/rules/builtin.yml`.

## Validation

`python tools/treeqa/scripts/validate.py [repo ...]` compares treeqa with astqa on this repository (astqa equals ESLint `complexity`: 802 of 802 functions, cyclomatic and cognitive) and with lizard on other repositories. On the RealWorld implementations: Go 292/292 equal, Java 84/88 (88 within ±1), C# 84/104 (100 within ±1), Python 130/173 (142 within ±1); all four route tables recovered (19 operations).

## Limits

Auth is inferred from guard, middleware and dependency names; central security configuration (Spring Security, global filters) is not read, so Spring routes without annotations are `unknown`. Prefixes held in settings variables are not resolved. Optional authentication (`AuthMiddleware(false)`) looks like required authentication. Rules match tree shapes and do not follow data flow.
