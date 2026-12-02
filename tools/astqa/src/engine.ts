import esquery, { type Selector } from 'esquery';
import { COMPLEXITY, RULES } from './rules/index.ts';
import type { Finding, Rule } from './rules/types.ts';
import {
  measureFile,
  measureFunctions,
  type FileMetrics,
  type FunctionMetrics,
} from './metrics.ts';
import { extractRoutes, type Route } from './routes.ts';
import {
  functionName,
  isFunction,
  keys,
  snippet,
  walk,
  type Node,
  type SourceFile,
} from './tree.ts';

export interface FileResult {
  path: string;
  metrics: FileMetrics;
  functions: FunctionMetrics[];
  findings: Finding[];
  routes: Route[];
}

const compiled = new Map<string, Selector>();

export function selector(source: string): Selector {
  let parsed = compiled.get(source);
  if (!parsed) {
    parsed = esquery.parse(source);
    compiled.set(source, parsed);
  }
  return parsed;
}

export function matches(
  node: Node,
  sel: Selector,
  parents: readonly Node[],
): boolean {
  return esquery.matches(node, sel, [...parents].reverse(), {
    visitorKeys: keys,
  });
}

function scopeOf(parents: readonly Node[]): string {
  for (let i = parents.length - 1; i >= 0; i -= 1) {
    const node = parents[i];
    if (isFunction(node)) return functionName(node, parents.slice(0, i));
  }
  const cls = parents.findLast((p) => p.type === 'ClassDeclaration');
  return cls && cls.type === 'ClassDeclaration' && cls.id
    ? cls.id.name
    : '<module>';
}

function finding(
  rule: Pick<Rule, 'id' | 'severity' | 'cwe' | 'fix'>,
  file: SourceFile,
  line: number,
  scope: string,
  message: string,
): Finding {
  return {
    rule: rule.id,
    severity: rule.severity,
    ...(rule.cwe ? { cwe: rule.cwe } : {}),
    file: file.path,
    line,
    scope,
    message,
    fix: rule.fix,
    snippet: snippet(file, line),
  };
}

export function runRules(
  file: SourceFile,
  rules: Rule[] = RULES,
): { findings: Finding[]; routes: Route[] } {
  const active = rules.filter((r) => !r.files || r.files.test(file.path));
  const findings: Finding[] = [];
  let parents: readonly Node[] = [];
  const listeners: {
    sel: Selector;
    rule: Rule;
    handler: (node: Node) => void;
  }[] = [];
  for (const rule of active) {
    if (!rule.listeners) continue;
    const ctx = {
      file,
      ancestors: () => parents,
      scope: () => scopeOf(parents),
      report: (node: Node, message?: string) => {
        findings.push(
          finding(
            rule,
            file,
            node.loc.start.line,
            scopeOf(parents),
            message ?? rule.description,
          ),
        );
      },
    };
    for (const [source, handler] of Object.entries(rule.listeners(ctx)))
      listeners.push({ sel: selector(source), rule, handler });
  }
  if (listeners.length) {
    walk(file.ast, (node, stack) => {
      parents = stack;
      for (const l of listeners)
        if (matches(node, l.sel, stack)) l.handler(node);
    });
  }
  const routes = extractRoutes(file);
  for (const route of routes) {
    for (const rule of rules) {
      if (!rule.routes) continue;
      rule.routes(route, (message) =>
        findings.push(
          finding(
            rule,
            file,
            route.line,
            `${route.controller}.${route.handler}`,
            message,
          ),
        ),
      );
    }
  }
  return { findings, routes };
}

const complexityRule = {
  id: 'complexity/function',
  severity: 'low' as const,
  fix: 'split the function: extract the branches into named helpers or a lookup table',
};

export function analyzeSource(file: SourceFile): FileResult {
  const functions = measureFunctions(file);
  const metrics = measureFile(file, functions);
  const { findings, routes } = runRules(file);
  const testFile = /\.(spec|e2e-spec|test)\.tsx?$/.test(file.path);
  for (const fn of testFile ? [] : functions) {
    const over: string[] = [];
    if (fn.cyclomatic > COMPLEXITY.cyclomatic)
      over.push(`cyclomatic ${fn.cyclomatic} > ${COMPLEXITY.cyclomatic}`);
    if (fn.cognitive > COMPLEXITY.cognitive)
      over.push(`cognitive ${fn.cognitive} > ${COMPLEXITY.cognitive}`);
    if (fn.lines > COMPLEXITY.lines)
      over.push(`${fn.lines} lines > ${COMPLEXITY.lines}`);
    if (fn.params > COMPLEXITY.params)
      over.push(`${fn.params} params > ${COMPLEXITY.params}`);
    if (over.length)
      findings.push(
        finding(
          complexityRule,
          file,
          fn.line,
          fn.name,
          `${fn.name}: ${over.join(', ')}`,
        ),
      );
  }
  findings.sort((a, b) => a.line - b.line);
  return { path: file.path, metrics, functions, findings, routes };
}

export function query(
  file: SourceFile,
  source: string,
): { line: number; scope: string; text: string }[] {
  const sel = selector(source);
  const out: { line: number; scope: string; text: string }[] = [];
  walk(file.ast, (node, stack) => {
    if (matches(node, sel, stack))
      out.push({
        line: node.loc.start.line,
        scope: scopeOf(stack),
        text: snippet(file, node.loc.start.line),
      });
  });
  return out;
}
