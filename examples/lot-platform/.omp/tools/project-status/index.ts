import type { CustomToolFactory } from '@oh-my-pi/pi-coding-agent';
import { existsSync, readFileSync } from 'node:fs';
import { join } from 'node:path';

const factory: CustomToolFactory = (pi) => ({
  name: 'project_status',
  label: 'Project status',
  description:
    'One-call situation report for Lot-Platform: branch and uncommitted files, open OpenSpec changes with task progress, last codeqa grade, and whether the AI toolchain (pnpm ai:check) is consistent. Call it at the start of a task.',
  parameters: pi.zod.object({}),
  async execute(_id, _params, _onUpdate, _ctx, signal) {
    const run = async (cmd: string, args: string[]) => {
      const r = await pi.exec(cmd, args, { cwd: pi.cwd, signal });
      return (r.stdout || r.stderr || '').trim();
    };
    const branch = await run('git', ['branch', '--show-current']);
    const dirty = (await run('git', ['status', '--short']))
      .split('\n')
      .filter(Boolean);
    const changes = await run('pnpm', ['exec', 'openspec', 'list']);
    const check = await pi.exec('node', ['scripts/ai/ai.mjs', 'check'], {
      cwd: pi.cwd,
      signal,
    });
    const reportPath = join(pi.cwd, '.quality', 'report.json');
    const quality = existsSync(reportPath)
      ? (() => {
          const m = JSON.parse(readFileSync(reportPath, 'utf8')).repo_metrics;
          return `grade ${m.grade}, index ${Number(m.quality_index).toFixed(1)}`;
        })()
      : 'not measured yet – run codeqa_analyze';
    const text = [
      `branch: ${branch || 'detached'} · uncommitted: ${dirty.length}`,
      `codeqa: ${quality}`,
      `ai toolchain: ${check.code === 0 ? 'consistent' : 'inconsistent – run pnpm ai:fix'}`,
      '',
      changes,
    ].join('\n');
    return {
      content: [{ type: 'text', text }],
      details: { branch, dirty: dirty.length, aiCheck: check.code === 0 },
    };
  },
});

export default factory;
