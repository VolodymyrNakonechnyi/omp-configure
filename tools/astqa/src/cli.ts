#!/usr/bin/env node
import { mkdirSync, writeFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { parseArgs } from 'node:util';
import { diffProject } from './diff.ts';
import { query } from './engine.ts';
import {
  analyzeProject,
  gitRoot,
  projectFiles,
  readSource,
} from './project.ts';
import { RULES } from './rules/index.ts';
import type { Finding } from './rules/types.ts';

const ORDER = { high: 0, medium: 1, low: 2 } as const;

function save(root: string, out: string, data: unknown): string {
  const path = resolve(root, out);
  mkdirSync(dirname(path), { recursive: true });
  writeFileSync(path, JSON.stringify(data, null, 2) + '\n');
  return out;
}

function line(f: Finding): string {
  return `- ${f.severity.padEnd(6)} ${f.rule}${f.cwe ? ` (${f.cwe})` : ''} ${f.file}:${f.line} – ${f.message}`;
}

const usage = `astqa – AST analyzer for Lot-Platform (typescript-estree + esquery)

  astqa analyze [--top N] [--out .quality/ast.json] [--ref <git ref>] [--json]
  astqa query '<esquery selector>' [--files <regex>] [--limit N]
  astqa routes [--json]
  astqa diff --base <ref> [--out .quality/ast-diff.json] [--json]
  astqa rules`;

function main(argv: string[]): number {
  const [command, ...rest] = argv;
  const { values, positionals } = parseArgs({
    args: rest,
    allowPositionals: true,
    options: {
      top: { type: 'string', default: '10' },
      out: { type: 'string' },
      ref: { type: 'string' },
      base: { type: 'string' },
      files: { type: 'string' },
      limit: { type: 'string', default: '50' },
      json: { type: 'boolean', default: false },
      root: { type: 'string' },
    },
  });
  const root = values.root ?? gitRoot(process.cwd());
  const top = Number(values.top);

  if (command === 'analyze') {
    const report = analyzeProject(root, values.ref);
    const out = save(root, values.out ?? '.quality/ast.json', report);
    if (values.json) {
      process.stdout.write(JSON.stringify(report.summary, null, 2) + '\n');
      return 0;
    }
    const s = report.summary;
    const findings = [...report.findings].sort(
      (a, b) =>
        ORDER[a.severity] - ORDER[b.severity] || a.file.localeCompare(b.file),
    );
    const complex = report.files
      .flatMap((f) => f.functions.map((fn) => ({ ...fn, file: f.path })))
      .sort((a, b) => b.cognitive - a.cognitive)
      .slice(0, Math.min(top, 5));
    const hubs = [...report.files]
      .sort((a, b) => b.fanIn - a.fanIn)
      .slice(0, 3);
    const lines = [
      `${s.files} files · ${s.sloc} SLOC · ${s.functions} functions · mean V(G) ${s.meanCyclomatic.toFixed(2)} · p90 ${s.p90Cyclomatic} · ${report.millis} ms`,
      `routes ${s.routes} (public ${s.publicRoutes}) · import cycles ${s.cycles} · explicit any ${s.anyTypes}${report.parseErrors.length ? ` · parse errors ${report.parseErrors.length}` : ''}`,
      `findings: ${
        Object.entries(s.bySeverity)
          .map(([k, v]) => `${k} ${v}`)
          .join(', ') || 'none'
      }`,
      '',
      ...findings
        .filter((f) => f.rule !== 'complexity/function')
        .slice(0, top)
        .map(line),
      '',
      'most complex functions (cognitive / cyclomatic):',
      ...complex.map(
        (f) =>
          `- ${f.cognitive} / ${f.cyclomatic}  ${f.file}:${f.line} ${f.name}`,
      ),
      '',
      `most imported modules: ${hubs.map((h) => `${h.path} (${h.fanIn})`).join(', ')}`,
      `full report: ${out}`,
    ];
    process.stdout.write(lines.join('\n') + '\n');
    return 0;
  }

  if (command === 'query') {
    const selector = positionals[0];
    if (!selector)
      throw new Error(
        'query needs an esquery selector, e.g. "MethodDefinition[key.name=/^approve/]"',
      );
    const filter = values.files ? new RegExp(values.files) : null;
    const limit = Number(values.limit);
    let total = 0;
    const out: string[] = [];
    for (const path of projectFiles(root)) {
      if (filter && !filter.test(path)) continue;
      const source = readSource(root, path);
      if (!source) continue;
      for (const m of query(source, selector)) {
        total += 1;
        if (out.length < limit)
          out.push(`${path}:${m.line} [${m.scope}] ${m.text}`);
      }
    }
    process.stdout.write(
      [
        `${total} match${total === 1 ? '' : 'es'} for ${selector}`,
        ...out,
        total > limit ? `… ${total - limit} more` : '',
      ]
        .filter(Boolean)
        .join('\n') + '\n',
    );
    return 0;
  }

  if (command === 'routes') {
    const report = analyzeProject(root);
    if (values.json) {
      process.stdout.write(JSON.stringify(report.routes, null, 2) + '\n');
      return 0;
    }
    const rows = report.routes.map(
      (r) =>
        `${r.method.padEnd(6)} ${r.path.padEnd(36)} ${r.auth.padEnd(13)} ${(r.guards.join(',') || '–').padEnd(16)} ${r.throttle.padEnd(14)} ${r.currentUser.length ? 'user' : '–'}`,
    );
    process.stdout.write(
      [
        `${'METHOD'.padEnd(6)} ${'PATH'.padEnd(36)} ${'AUTH'.padEnd(13)} ${'GUARDS'.padEnd(16)} ${'THROTTLE'.padEnd(14)} ACTOR`,
        ...rows,
      ].join('\n') + '\n',
    );
    return 0;
  }

  if (command === 'diff') {
    if (!values.base) throw new Error('diff needs --base <ref>');
    const report = diffProject(root, values.base);
    const out = save(root, values.out ?? '.quality/ast-diff.json', report);
    if (values.json) {
      process.stdout.write(JSON.stringify(report, null, 2) + '\n');
      return 0;
    }
    const fmt = (m?: { cyclomatic: number; cognitive: number }) =>
      m ? `${m.cognitive}/${m.cyclomatic}` : '–';
    const lines = [
      `${report.files.length} changed TypeScript files against ${report.base} (${report.mergeBase.slice(0, 7)})`,
      '',
      `routes changed (${report.routes.length}):`,
      ...report.routes.map(
        (r) =>
          `- ${r.change} ${r.key}${r.fields.length ? ': ' + r.fields.join('; ') : ''}`,
      ),
      '',
      `attention (${report.attention.length}):`,
      ...report.attention.map(
        (a) => `- ${a.file}:${a.line} ${a.route}: ${a.message}`,
      ),
      '',
      `new findings (${report.newFindings.length}):`,
      ...report.newFindings.map(line),
      `fixed findings (${report.fixedFindings.length}):`,
      ...report.fixedFindings.map(line),
      `still open in changed files (${report.carried.length}): ${[...new Set(report.carried.map((f) => f.rule))].join(', ') || 'none'}`,
      '',
      `functions (cognitive/cyclomatic):`,
      ...report.functions.map(
        (f) =>
          `- ${f.change} ${f.file} ${f.name} ${fmt(f.before)} → ${fmt(f.after)}`,
      ),
      `full report: ${out}`,
    ];
    process.stdout.write(lines.join('\n') + '\n');
    return 0;
  }

  if (command === 'rules') {
    process.stdout.write(
      RULES.map(
        (r) =>
          `${r.id} [${r.severity}${r.cwe ? `, ${r.cwe}` : ''}] – ${r.description}`,
      )
        .concat(
          'complexity/function [low] – cyclomatic > 10, cognitive > 15, > 60 lines or > 5 params',
        )
        .join('\n') + '\n',
    );
    return 0;
  }

  process.stdout.write(usage + '\n');
  return command ? 1 : 0;
}

try {
  process.exitCode = main(process.argv.slice(2));
} catch (error) {
  process.stderr.write(`astqa: ${(error as Error).message}\n`);
  process.exitCode = 2;
}
