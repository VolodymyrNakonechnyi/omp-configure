import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { analyzeSource, type FileResult } from './engine.ts';
import { buildGraph, importsOf } from './graph.ts';
import { parseSource, type SourceFile } from './tree.ts';
import type { Finding } from './rules/types.ts';
import type { Route } from './routes.ts';

import { SCOPE } from './config.ts';

export { SCOPE };
const SKIP = /(\.d\.ts$|\/dist\/|\/node_modules\/|\/drizzle\/)/;

export function gitRoot(cwd: string): string {
  return execFileSync('git', ['rev-parse', '--show-toplevel'], {
    cwd,
    encoding: 'utf8',
  }).trim();
}

export function git(root: string, args: string[]): string {
  return execFileSync('git', args, {
    cwd: root,
    encoding: 'utf8',
    maxBuffer: 64 * 1024 * 1024,
    stdio: ['ignore', 'pipe', 'ignore'],
  });
}

export function projectFiles(root: string, ref?: string): string[] {
  const list = ref
    ? git(root, ['ls-tree', '-r', '--name-only', ref])
    : git(root, ['ls-files', '--cached', '--others', '--exclude-standard']);
  return list
    .split('\n')
    .filter((p) => SCOPE.test(p) && !SKIP.test(p))
    .sort();
}

export function readSource(
  root: string,
  path: string,
  ref?: string,
): SourceFile | null {
  try {
    const code = ref
      ? git(root, ['show', `${ref}:${path}`])
      : readFileSync(join(root, path), 'utf8');
    return parseSource(path, code);
  } catch {
    return null;
  }
}

export interface FileReport extends FileResult {
  imports: string[];
  fanIn: number;
  fanOut: number;
  instability: number;
  cycle: number | null;
}

export interface Report {
  root: string;
  ref: string;
  generatedAt: string;
  millis: number;
  files: FileReport[];
  routes: Route[];
  findings: Finding[];
  parseErrors: { path: string; error: string }[];
  summary: {
    files: number;
    sloc: number;
    functions: number;
    meanCyclomatic: number;
    p90Cyclomatic: number;
    complexFunctions: number;
    anyTypes: number;
    routes: number;
    publicRoutes: number;
    mutatingRoutesWithoutThrottle: number;
    cycles: number;
    bySeverity: Record<string, number>;
    byRule: Record<string, number>;
  };
}

function percentile(values: number[], p: number): number {
  if (!values.length) return 0;
  const sorted = [...values].sort((a, b) => a - b);
  return sorted[Math.min(sorted.length - 1, Math.floor(p * sorted.length))];
}

export function analyzeProject(root: string, ref?: string): Report {
  const started = performance.now();
  const results: FileResult[] = [];
  const sources = new Map<string, SourceFile>();
  const parseErrors: Report['parseErrors'] = [];
  for (const path of projectFiles(root, ref)) {
    let source: SourceFile | null;
    try {
      source = readSource(root, path, ref);
      if (!source) continue;
      results.push(analyzeSource(source));
      sources.set(path, source);
    } catch (error) {
      parseErrors.push({
        path,
        error: String((error as Error).message ?? error).split('\n')[0],
      });
    }
  }
  const edges = new Map<string, string[]>();
  for (const [path, source] of sources)
    edges.set(path, importsOf(root, source));
  const graph = buildGraph(edges);
  const files: FileReport[] = results.map((r) => {
    const node = graph.get(r.path)!;
    return {
      ...r,
      imports: node.imports,
      fanIn: node.fanIn,
      fanOut: node.fanOut,
      instability: node.instability,
      cycle: node.cycle,
    };
  });
  const functions = files.flatMap((f) => f.functions);
  const findings = files.flatMap((f) => f.findings);
  const routes = files.flatMap((f) => f.routes);
  const count = (key: (f: Finding) => string) =>
    findings.reduce<Record<string, number>>(
      (acc, f) => ({ ...acc, [key(f)]: (acc[key(f)] ?? 0) + 1 }),
      {},
    );
  const cc = functions.map((f) => f.cyclomatic);
  return {
    root,
    ref: ref ?? 'working tree',
    generatedAt: new Date().toISOString(),
    millis: Math.round(performance.now() - started),
    files,
    routes,
    findings,
    parseErrors,
    summary: {
      files: files.length,
      sloc: files.reduce((a, f) => a + f.metrics.sloc, 0),
      functions: functions.length,
      meanCyclomatic: cc.length ? cc.reduce((a, b) => a + b, 0) / cc.length : 0,
      p90Cyclomatic: percentile(cc, 0.9),
      complexFunctions: findings.filter((f) => f.rule === 'complexity/function')
        .length,
      anyTypes: files.reduce((a, f) => a + f.metrics.anyTypes, 0),
      routes: routes.length,
      publicRoutes: routes.filter((r) => r.auth === 'public').length,
      mutatingRoutesWithoutThrottle: findings.filter(
        (f) => f.rule === 'api/mutation-skips-throttle',
      ).length,
      cycles: new Set(files.map((f) => f.cycle).filter((c) => c !== null)).size,
      bySeverity: count((f) => f.severity),
      byRule: count((f) => f.rule),
    },
  };
}
