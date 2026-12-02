import { analyzeSource, type FileResult } from './engine.ts';
import { git, readSource, SCOPE } from './project.ts';
import type { Finding } from './rules/types.ts';
import type { Route } from './routes.ts';

export interface FunctionChange {
  file: string;
  name: string;
  change: 'added' | 'removed' | 'changed';
  before?: { cyclomatic: number; cognitive: number; lines: number };
  after?: { cyclomatic: number; cognitive: number; lines: number };
}

export interface RouteChange {
  key: string;
  change: 'added' | 'removed' | 'changed';
  fields: string[];
  before?: Route;
  after?: Route;
}

export interface Attention {
  route: string;
  file: string;
  line: number;
  message: string;
}

export interface DiffReport {
  base: string;
  mergeBase: string;
  files: string[];
  newFindings: Finding[];
  fixedFindings: Finding[];
  functions: FunctionChange[];
  routes: RouteChange[];
  carried: Finding[];
  attention: Attention[];
}

const TEST = /\.(spec|e2e-spec|test)\.tsx?$/;

const findingKey = (f: Finding): string =>
  `${f.file}|${f.rule}|${f.scope}|${f.message.replace(/\d+/g, '#')}`;
const pick = (m: { cyclomatic: number; cognitive: number; lines: number }) => ({
  cyclomatic: m.cyclomatic,
  cognitive: m.cognitive,
  lines: m.lines,
});

function routeKey(r: Route): string {
  return `${r.method} ${r.path}`;
}

function routeFields(a: Route, b: Route): string[] {
  const fields: string[] = [];
  if (a.auth !== b.auth) fields.push(`auth ${a.auth} → ${b.auth}`);
  if (a.guards.join() !== b.guards.join())
    fields.push(`guards [${a.guards.join(', ')}] → [${b.guards.join(', ')}]`);
  if (a.throttle !== b.throttle)
    fields.push(`throttle ${a.throttle} → ${b.throttle}`);
  if (a.currentUser.join() !== b.currentUser.join())
    fields.push(
      `current user [${a.currentUser.join(', ')}] → [${b.currentUser.join(', ')}]`,
    );
  const calls = (r: Route) =>
    r.calls
      .map((c) => `${c.target}.${c.method}(${c.args.join(', ')})`)
      .join('; ');
  if (calls(a) !== calls(b))
    fields.push(`calls ${calls(a) || '–'} → ${calls(b) || '–'}`);
  return fields;
}

export function diffProject(root: string, base: string): DiffReport {
  const mergeBase = git(root, ['merge-base', base, 'HEAD']).trim();
  const changed = new Set(
    git(root, ['diff', '--name-only', mergeBase])
      .split('\n')
      .concat(
        git(root, ['ls-files', '--others', '--exclude-standard']).split('\n'),
      )
      .filter((p) => SCOPE.test(p) && !p.endsWith('.d.ts')),
  );
  const files = [...changed].sort();
  const before: FileResult[] = [];
  const after: FileResult[] = [];
  for (const path of files) {
    const old = readSource(root, path, mergeBase);
    const now = readSource(root, path);
    if (old) before.push(analyzeSource(old));
    if (now) after.push(analyzeSource(now));
  }
  const oldFindings = new Map(
    before.flatMap((r) => r.findings).map((f) => [findingKey(f), f]),
  );
  const newFindings = new Map(
    after.flatMap((r) => r.findings).map((f) => [findingKey(f), f]),
  );
  const functions: FunctionChange[] = [];
  for (const path of files.filter((p) => !TEST.test(p))) {
    const a = new Map(
      (before.find((r) => r.path === path)?.functions ?? []).map((f) => [
        f.name,
        f,
      ]),
    );
    const b = new Map(
      (after.find((r) => r.path === path)?.functions ?? []).map((f) => [
        f.name,
        f,
      ]),
    );
    for (const [name, f] of b) {
      const old = a.get(name);
      if (!old) {
        if (!name.startsWith('<') || f.cyclomatic > 1)
          functions.push({ file: path, name, change: 'added', after: pick(f) });
      } else if (
        old.cyclomatic !== f.cyclomatic ||
        old.cognitive !== f.cognitive ||
        old.lines !== f.lines
      )
        functions.push({
          file: path,
          name,
          change: 'changed',
          before: pick(old),
          after: pick(f),
        });
    }
    for (const [name, f] of a)
      if (!b.has(name))
        functions.push({
          file: path,
          name,
          change: 'removed',
          before: pick(f),
        });
  }
  const oldRoutes = new Map(
    before.flatMap((r) => r.routes).map((r) => [routeKey(r), r]),
  );
  const newRoutes = new Map(
    after.flatMap((r) => r.routes).map((r) => [routeKey(r), r]),
  );
  const routes: RouteChange[] = [];
  for (const [key, r] of newRoutes) {
    const old = oldRoutes.get(key);
    if (!old) routes.push({ key, change: 'added', fields: [], after: r });
    else {
      const fields = routeFields(old, r);
      if (fields.length)
        routes.push({ key, change: 'changed', fields, before: old, after: r });
    }
  }
  for (const [key, r] of oldRoutes)
    if (!newRoutes.has(key))
      routes.push({ key, change: 'removed', fields: [], before: r });
  const carried = [...newFindings]
    .filter(([k]) => oldFindings.has(k))
    .map(([, f]) => f);
  const attention: Attention[] = [];
  for (const change of routes) {
    if (
      change.change !== 'changed' ||
      !change.after ||
      !change.fields.some((f) => f.startsWith('guards') || f.startsWith('auth'))
    )
      continue;
    const r = change.after;
    const open = [...newFindings.values()].filter(
      (f) =>
        f.file === r.file &&
        f.line === r.line &&
        (f.rule === 'api/actor-not-forwarded' ||
          f.rule === 'api/mutation-skips-throttle'),
    );
    for (const f of open)
      attention.push({
        route: change.key,
        file: r.file,
        line: r.line,
        message: `access changed (${change.fields.filter((x) => /^(guards|auth)/.test(x)).join('; ')}) on a route that still has ${f.rule}: ${f.message}`,
      });
  }
  return {
    base,
    mergeBase,
    files,
    newFindings: [...newFindings]
      .filter(([k]) => !oldFindings.has(k))
      .map(([, f]) => f),
    fixedFindings: [...oldFindings]
      .filter(([k]) => !newFindings.has(k))
      .map(([, f]) => f),
    functions,
    routes,
    carried,
    attention,
  };
}
