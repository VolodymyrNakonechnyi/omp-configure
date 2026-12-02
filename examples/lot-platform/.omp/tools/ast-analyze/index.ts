import type { CustomToolFactory } from '@oh-my-pi/pi-coding-agent';

const factory: CustomToolFactory = (pi) => ({
  name: 'ast_analyze',
  label: 'astqa',
  description:
    'Analyze the TypeScript AST of Lot-Platform with astqa (typescript-estree, the ESLint parser). mode "summary": function metrics (cyclomatic as ESLint complexity, cognitive, nesting), module graph and cycles, findings of the AST rules with file:line, rule, CWE and fix. mode "routes": the NestJS route table – method, path, public/authenticated, guards, throttle, whether the acting user reaches the service. mode "diff": structural diff against a base ref – route access changes, attention items (access widened on a route that keeps an open finding), new and fixed findings, function complexity deltas. Use before reading code by hand.',
  parameters: pi.zod.object({
    mode: pi.zod
      .enum(['summary', 'routes', 'diff'])
      .optional()
      .describe('summary (default), routes or diff'),
    base: pi.zod
      .string()
      .optional()
      .describe('Base ref for mode diff, default main'),
    top: pi.zod
      .number()
      .int()
      .min(1)
      .max(100)
      .optional()
      .describe('How many findings to list in summary, default 15'),
  }),
  async execute(_id, params, onUpdate, _ctx, signal) {
    const mode = params.mode ?? 'summary';
    onUpdate?.({ content: [{ type: 'text', text: `astqa ${mode}…` }] });
    const args =
      mode === 'routes'
        ? ['routes']
        : mode === 'diff'
          ? ['diff', '--base', params.base ?? 'main']
          : ['analyze', '--top', String(params.top ?? 15)];
    const run = await pi.exec('node', ['tools/astqa/src/cli.ts', ...args], {
      cwd: pi.cwd,
      signal,
    });
    if (run.code !== 0)
      throw new Error(run.stderr || run.stdout || 'astqa failed');
    return {
      content: [{ type: 'text', text: run.stdout.trim() }],
      details: { mode },
    };
  },
});

export default factory;
