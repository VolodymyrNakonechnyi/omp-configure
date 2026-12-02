import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { mkdirSync, mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { test } from 'node:test';
import { diffProject } from '../src/diff.ts';
import { query } from '../src/engine.ts';
import { buildGraph } from '../src/graph.ts';
import { analyzeProject } from '../src/project.ts';
import { source } from './helpers.ts';

function repo(files: Record<string, string>): string {
  const root = mkdtempSync(join(tmpdir(), 'astqa-'));
  const git = (...args: string[]) =>
    execFileSync('git', args, { cwd: root, stdio: 'ignore' });
  git('init', '-q', '-b', 'main');
  git('config', 'user.email', 'test@example.com');
  git('config', 'user.name', 'test');
  write(root, files);
  git('add', '.');
  git('commit', '-qm', 'base');
  return root;
}

function write(root: string, files: Record<string, string>): void {
  for (const [path, code] of Object.entries(files)) {
    mkdirSync(dirname(join(root, path)), { recursive: true });
    writeFileSync(join(root, path), code);
  }
}

const CONTROLLER = (
  guard: string,
) => `@Controller('lots') export class LotsController {
  constructor(private readonly lotsService: LotsService) {}
  @Post(':id/approve') @UseGuards(${guard}) approve(@Param() { id }: Dto) { return this.lotsService.approveLot(id); }
}`;

test('graph: fan-in, fan-out, instability and cycles of value imports only', () => {
  const g = buildGraph(
    new Map([
      ['a', ['b']],
      ['b', ['c']],
      ['c', ['b']],
      ['d', ['a']],
    ]),
  );
  assert.equal(g.get('a')!.fanIn, 1);
  assert.equal(g.get('a')!.instability, 0.5);
  assert.equal(g.get('b')!.cycle, g.get('c')!.cycle);
  assert.equal(g.get('a')!.cycle, null);
});

test('project analysis reads only product sources and resolves relative imports', () => {
  const root = repo({
    'apps/api/src/a.ts':
      "import { b } from './b';\nimport type { T } from './c';\nexport const a = b;",
    'apps/api/src/b.ts': 'export const b = 1;',
    'apps/api/src/c.ts': "import { a } from './a';\nexport type T = typeof a;",
    'apps/api/dist/a.js': 'x',
    'scripts/tool.ts': 'export {}',
  });
  const report = analyzeProject(root);
  assert.deepEqual(
    report.files.map((f) => f.path),
    ['apps/api/src/a.ts', 'apps/api/src/b.ts', 'apps/api/src/c.ts'],
  );
  const a = report.files.find((f) => f.path === 'apps/api/src/a.ts')!;
  assert.deepEqual(a.imports, ['apps/api/src/b.ts']);
  assert.equal(report.summary.cycles, 0);
});

test('diff reports route access changes and escalates routes that still miss the actor', () => {
  const root = repo({
    'apps/api/src/lots/lots.controller.ts': CONTROLLER('AdminGuard'),
  });
  write(root, {
    'apps/api/src/lots/lots.controller.ts': CONTROLLER('ModeratorGuard'),
  });
  const report = diffProject(root, 'main');
  assert.equal(report.routes.length, 1);
  assert.deepEqual(report.routes[0].fields, [
    'guards [AdminGuard] → [ModeratorGuard]',
  ]);
  assert.equal(report.attention.length, 1);
  assert.match(report.attention[0].message, /api\/actor-not-forwarded/);
  assert.equal(report.newFindings.length, 0);
});

test('query runs an esquery selector like ESLint no-restricted-syntax', () => {
  const file = source(
    'apps/api/src/x.ts',
    'class L { approveLot(id) {} rejectLot(id, user) {} list() {} }',
  );
  const hits = query(
    file,
    'MethodDefinition[key.name=/^(approve|reject)/][value.params.length<2]',
  );
  assert.equal(hits.length, 1);
  assert.equal(hits[0].scope, 'L');
});
