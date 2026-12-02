import type { CustomToolFactory } from '@oh-my-pi/pi-coding-agent';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';

interface FileRow {
  path: string;
  risk: number;
  risk_level: string;
  actions: string[];
  metrics: Record<string, number | boolean>;
  findings: {
    agent: string;
    rule: string;
    message: string;
    line?: number;
    severity?: string;
  }[];
}

const factory: CustomToolFactory = (pi) => ({
  name: 'codeqa_analyze',
  label: 'codeqa',
  description:
    'Measure Lot-Platform with the codeqa multi-agent analyzer: grade A–E, quality index, riskiest files with actions, security findings. Writes .quality/report.json. Use at the start of every quality run and before deciding what to fix.',
  parameters: pi.zod.object({
    at: pi.zod
      .string()
      .optional()
      .describe('Snapshot date YYYY-MM-DD; omit for the working tree'),
    top: pi.zod
      .number()
      .int()
      .min(1)
      .max(50)
      .optional()
      .describe('How many risky files to list, default 10'),
  }),
  async execute(_id, params, onUpdate, _ctx, signal) {
    onUpdate?.({ content: [{ type: 'text', text: 'Running codeqa…' }] });
    const args = params.at ? ['--at', params.at] : [];
    const run = await pi.exec('bash', ['scripts/quality/analyze.sh', ...args], {
      cwd: pi.cwd,
      signal,
    });
    if (run.code !== 0)
      throw new Error(run.stderr || run.stdout || 'codeqa failed');

    const report = JSON.parse(
      readFileSync(join(pi.cwd, '.quality', 'report.json'), 'utf8'),
    );
    const m = report.repo_metrics;
    const files: FileRow[] = report.files;
    const top = files.slice(0, params.top ?? 10);
    const security = files.flatMap((f) =>
      f.findings
        .filter((x) => x.agent === 'security')
        .map(
          (x) =>
            `${f.path}:${x.line ?? '?'} ${x.rule} (${x.severity}) ${x.message}`,
        ),
    );
    const untested = files
      .filter((f) => f.risk_level !== 'low' && !f.metrics.has_test)
      .map((f) => f.path);
    const text = [
      `grade ${m.grade} · index ${Number(m.quality_index).toFixed(1)} · ${m.source_files} files · ${m.sloc} SLOC · modules with tests ${(Number(m.modules_with_tests) * 100).toFixed(0)}%`,
      '',
      'riskiest files:',
      ...top.map(
        (f) =>
          `- ${f.risk_level.padEnd(8)} ${f.risk.toFixed(2)} ${f.path} → ${f.actions.join(', ') || 'none'}`,
      ),
      '',
      `security findings (${security.length}):`,
      ...security.slice(0, 20).map((s) => `- ${s}`),
      '',
      `medium+ risk without tests (${untested.length}): ${untested.slice(0, 15).join(', ')}`,
      '',
      'full report: .quality/report.json, .quality/report.md',
    ].join('\n');
    return {
      content: [{ type: 'text', text }],
      details: {
        grade: m.grade,
        index: m.quality_index,
        top: top.map((f) => f.path),
      },
    };
  },
});

export default factory;
