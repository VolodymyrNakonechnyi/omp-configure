import type { CustomToolFactory } from '@oh-my-pi/pi-coding-agent';

const factory: CustomToolFactory = (pi) => ({
  name: 'ast_query',
  label: 'AST query',
  description:
    'Find code by its syntax tree: run an esquery selector (the syntax of ESLint no-restricted-syntax) over every TypeScript file of apps/ and packages/ and get file:line, the enclosing function and the source line. Examples: "MethodDefinition[key.name=/^(approve|reject)/]" – moderation actions; "Decorator[expression.callee.name=\'SkipThrottle\']"; "CallExpression[callee.property.name=\'set\'] > ObjectExpression > Property[key.name=\'status\']"; "TSAnyKeyword". Node types are TSESTree (typescript-estree).',
  parameters: pi.zod.object({
    selector: pi.zod.string().describe('esquery selector over TSESTree nodes'),
    files: pi.zod
      .string()
      .optional()
      .describe('Regex on repo paths, e.g. "^apps/api/src/lots/"'),
    limit: pi.zod.number().int().min(1).max(200).optional(),
  }),
  async execute(_id, params, _onUpdate, _ctx, signal) {
    const args = [
      'tools/astqa/src/cli.ts',
      'query',
      params.selector,
      '--limit',
      String(params.limit ?? 50),
    ];
    if (params.files) args.push('--files', params.files);
    const run = await pi.exec('node', args, { cwd: pi.cwd, signal });
    if (run.code !== 0)
      throw new Error(run.stderr || run.stdout || 'astqa query failed');
    return { content: [{ type: 'text', text: run.stdout.trim() }] };
  },
});

export default factory;
