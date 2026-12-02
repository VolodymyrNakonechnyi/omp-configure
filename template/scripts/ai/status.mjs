#!/usr/bin/env node
import { spawnSync } from 'node:child_process';
import { existsSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
const run = (cmd, args) => {
  const r = spawnSync(cmd, args, { cwd: ROOT, encoding: 'utf8' });
  return { code: r.status, out: `${r.stdout ?? ''}${r.stderr ?? ''}`.trim() };
};

const branch = run('git', ['branch', '--show-current']).out;
const dirty = run('git', ['status', '--short'])
  .out.split('\n')
  .filter(Boolean).length;
const report = join(ROOT, '.quality', 'report.json');
const quality = existsSync(report)
  ? (() => {
      const m = JSON.parse(readFileSync(report, 'utf8')).repo_metrics;
      return `grade ${m.grade}, index ${Number(m.quality_index).toFixed(1)}`;
    })()
  : 'not measured yet – run pnpm quality';
const check =
  run('node', ['scripts/ai/ai.mjs', 'check', '--no-omp']).code === 0;

console.log(`branch: ${branch || 'detached'} · uncommitted: ${dirty}`);
console.log(`codeqa: ${quality}`);
console.log(
  `ai setup: ${check ? 'consistent' : 'inconsistent – run pnpm ai:fix'}`,
);
console.log('');
console.log(run('pnpm', ['exec', 'openspec', 'list']).out);
