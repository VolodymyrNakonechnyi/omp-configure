import type { CustomToolFactory } from '@oh-my-pi/pi-coding-agent';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';

const factory: CustomToolFactory = (pi) => ({
  name: 'quality_review',
  label: 'Quality review',
  description:
    'Collect the evidence for reviewing an OpenSpec change: scenario coverage by tests, tasks, typecheck, lint, API tests with regressions separated from pre-existing failures, codeqa delta against the base branch, stream-rule hits on changed files, and the evidence-rule verdict. Writes docs/quality/reviews/<change>/REVIEW.md and evidence.json. Use before the agent review of a change.',
  parameters: pi.zod.object({
    change: pi.zod
      .string()
      .describe('OpenSpec change name, as in openspec/changes/<name>'),
    base: pi.zod.string().optional().describe('Base branch, default main'),
    skipTests: pi.zod
      .boolean()
      .optional()
      .describe('Skip running the API tests'),
  }),
  async execute(_id, params, onUpdate, _ctx, signal) {
    onUpdate?.({
      content: [{ type: 'text', text: `Reviewing ${params.change}…` }],
    });
    const args = [
      'scripts/review/review.mjs',
      params.change,
      '--base',
      params.base ?? 'main',
    ];
    if (params.skipTests) args.push('--skip-tests');
    const run = await pi.exec('node', args, { cwd: pi.cwd, signal });
    const dir = join(pi.cwd, 'docs', 'quality', 'reviews', params.change);
    let evidence: {
      verdict: string;
      blockers: string[];
      actions: { owner: string; what: string }[];
    };
    try {
      evidence = JSON.parse(readFileSync(join(dir, 'evidence.json'), 'utf8'));
    } catch {
      throw new Error(
        run.stderr ||
          run.stdout ||
          'pnpm review failed before writing evidence',
      );
    }
    const text = [
      run.stdout.trim(),
      '',
      'blockers:',
      ...(evidence.blockers.length
        ? evidence.blockers.map((b) => `- ${b}`)
        : ['- none']),
      '',
      'actions:',
      ...evidence.actions.map((a) => `- [${a.owner}] ${a.what}`),
      '',
      `report: docs/quality/reviews/${params.change}/REVIEW.md, evidence: evidence.json`,
    ].join('\n');
    return {
      content: [{ type: 'text', text }],
      details: { verdict: evidence.verdict },
    };
  },
});

export default factory;
