import { existsSync } from 'node:fs';
import { dirname, join, relative, resolve } from 'node:path';
import { walk, type SourceFile } from './tree.ts';

import { ALIASES } from './config.ts';

export { ALIASES };

export interface ModuleNode {
  path: string;
  imports: string[];
  importedBy: string[];
  fanOut: number;
  fanIn: number;
  instability: number;
  cycle: number | null;
}

function resolveImport(
  root: string,
  from: string,
  spec: string,
): string | null {
  if (spec in ALIASES) return ALIASES[spec];
  if (!spec.startsWith('.')) return null;
  const base = resolve(root, dirname(from), spec);
  const candidates = [
    base,
    `${base}.ts`,
    `${base}.tsx`,
    join(base, 'index.ts'),
    join(base, 'index.tsx'),
    base.replace(/\.js$/, '.ts'),
  ];
  const hit = candidates.find((c) => /\.tsx?$/.test(c) && existsSync(c));
  return hit ? relative(root, hit).split('\\').join('/') : null;
}

export function importsOf(root: string, file: SourceFile): string[] {
  const out = new Set<string>();
  walk(file.ast, (node) => {
    let source: string | undefined;
    if (
      node.type === 'ImportDeclaration' &&
      node.importKind !== 'type' &&
      !(
        node.specifiers.length > 0 &&
        node.specifiers.every(
          (s) => s.type === 'ImportSpecifier' && s.importKind === 'type',
        )
      )
    )
      source = node.source.value;
    if (
      (node.type === 'ExportAllDeclaration' ||
        node.type === 'ExportNamedDeclaration') &&
      node.source &&
      node.exportKind !== 'type'
    )
      source = node.source.value;
    if (
      node.type === 'ImportExpression' &&
      node.source.type === 'Literal' &&
      typeof node.source.value === 'string'
    )
      source = node.source.value;
    if (!source) return;
    const target = resolveImport(root, file.path, source);
    if (target && target !== file.path) out.add(target);
  });
  return [...out].sort();
}

export function buildGraph(
  edges: Map<string, string[]>,
): Map<string, ModuleNode> {
  const nodes = new Map<string, ModuleNode>();
  for (const path of edges.keys())
    nodes.set(path, {
      path,
      imports: [],
      importedBy: [],
      fanOut: 0,
      fanIn: 0,
      instability: 0,
      cycle: null,
    });
  for (const [from, targets] of edges) {
    for (const to of targets) {
      const target = nodes.get(to);
      if (!target) continue;
      nodes.get(from)!.imports.push(to);
      target.importedBy.push(from);
    }
  }
  for (const node of nodes.values()) {
    node.fanOut = node.imports.length;
    node.fanIn = node.importedBy.length;
    node.instability =
      node.fanIn + node.fanOut === 0
        ? 0
        : node.fanOut / (node.fanIn + node.fanOut);
  }
  let index = 0;
  let cycleId = 0;
  const stack: string[] = [];
  const onStack = new Set<string>();
  const idx = new Map<string, number>();
  const low = new Map<string, number>();
  const strong = (v: string): void => {
    idx.set(v, index);
    low.set(v, index);
    index += 1;
    stack.push(v);
    onStack.add(v);
    for (const w of nodes.get(v)!.imports) {
      if (!idx.has(w)) {
        strong(w);
        low.set(v, Math.min(low.get(v)!, low.get(w)!));
      } else if (onStack.has(w)) low.set(v, Math.min(low.get(v)!, idx.get(w)!));
    }
    if (low.get(v) === idx.get(v)) {
      const component: string[] = [];
      let w: string;
      do {
        w = stack.pop()!;
        onStack.delete(w);
        component.push(w);
      } while (w !== v);
      if (component.length > 1) {
        cycleId += 1;
        for (const member of component) nodes.get(member)!.cycle = cycleId;
      }
    }
  };
  for (const v of nodes.keys()) if (!idx.has(v)) strong(v);
  return nodes;
}
