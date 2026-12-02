#!/usr/bin/env node
import { spawnSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT =
  process.env.CLAUDE_PROJECT_DIR ??
  join(dirname(fileURLToPath(import.meta.url)), '..', '..');
const policy = await import(join(ROOT, '.omp', 'hooks', 'policy.ts'));
const OMP_TOOL = {
  Edit: 'edit',
  MultiEdit: 'edit',
  Write: 'write',
  NotebookEdit: 'notebook',
  Bash: 'bash',
};

let payload = {};
try {
  payload = JSON.parse(readFileSync(0, 'utf8') || '{}');
} catch {
  process.exit(0);
}
const tool = OMP_TOOL[payload.tool_name];
const input = payload.tool_input ?? {};
const phase = process.argv[2];

if (!tool) process.exit(0);

if (phase === 'pre') {
  const verdict =
    tool === 'bash'
      ? policy.checkBash(String(input.command ?? ''))
      : policy
          .editedPaths(tool, input)
          .map((file) => policy.checkPath(ROOT, file))
          .find(Boolean);
  if (verdict) {
    process.stderr.write(`${verdict.reason}\n`);
    process.exit(2);
  }
}

if (phase === 'post' && tool !== 'bash') {
  const files = policy
    .editedPaths(tool, input)
    .map((file) => policy.projectPath(ROOT, file))
    .filter(
      (file) =>
        !file.startsWith('..') &&
        policy.FORMATTABLE.test(file) &&
        !policy.NOT_FORMATTED.test(file),
    );
  if (files.length) {
    spawnSync(
      'pnpm',
      ['exec', 'prettier', '--log-level', 'warn', '--write', ...files],
      { cwd: ROOT, stdio: 'ignore' },
    );
  }
}
