import assert from 'node:assert/strict';
import { test } from 'node:test';
import { analyze } from './helpers.ts';

const fn = (code: string) => analyze('apps/api/src/x.ts', code).functions[0];

test('straight-line function has cyclomatic 1 and cognitive 0', () => {
  const m = fn('function f(a: number) { const b = a + 1; return b; }');
  assert.equal(m.cyclomatic, 1);
  assert.equal(m.cognitive, 0);
  assert.equal(m.nesting, 0);
  assert.equal(m.params, 1);
});

test('cyclomatic counts branches, loops, cases, catch, logical and optional chaining', () => {
  const m = fn(`function f(a?: { b?: number }, xs: number[] = []) {
    if (a && a.b) return 1;
    for (const x of xs) { while (x > 0) { break; } }
    switch (a?.b) { case 1: return 2; case 2: return 3; default: return 4; }
    try { g(); } catch { return a ? 5 : 6; }
  }`);
  assert.equal(m.cyclomatic, 1 + 1 + 1 + 1 + 1 + 1 + 2 + 1 + 1 + 1);
});

test('cognitive complexity adds nesting and counts logical sequences once', () => {
  const m = fn(`function f(a: boolean, b: boolean, c: boolean, xs: number[]) {
    if (a) {
      for (const x of xs) {
        if (b && c && x) return x;
      }
    } else if (b || c) {
      return 0;
    } else {
      return 1;
    }
  }`);
  assert.equal(m.cognitive, 1 + 2 + 3 + 1 + 1 + 1 + 1);
  assert.equal(m.nesting, 3);
});

test('nested functions are measured on their own', () => {
  const { functions } = analyze(
    'apps/api/src/x.ts',
    'export function outer(xs: number[]) { return xs.filter((x) => x > 0 && x < 9); }',
  );
  assert.deepEqual(
    functions.map((f) => [f.name, f.cyclomatic]),
    [
      ['outer', 1],
      ['<filter callback>', 2],
    ],
  );
});

test('class methods are named Class.method', () => {
  const { functions } = analyze(
    'apps/api/src/x.ts',
    'class LotsService { approveLot(id: string) { return id; } }',
  );
  assert.equal(functions[0].name, 'LotsService.approveLot');
});

test('file metrics count SLOC without comments and blank lines, any and non-null', () => {
  const { metrics } = analyze(
    'apps/api/src/x.ts',
    '// comment\n\nexport const a: any = 1;\n/* block */\nexport const b = a!;\n',
  );
  assert.equal(metrics.sloc, 2);
  assert.equal(metrics.anyTypes, 1);
  assert.equal(metrics.nonNullAssertions, 1);
  assert.equal(metrics.exports, 2);
});

test('complexity finding is raised above the threshold but not for tests', () => {
  const branches = Array.from(
    { length: 11 },
    (_, i) => `if (a === ${i}) return ${i};`,
  ).join('\n');
  const code = `export function big(a: number) { ${branches} return -1; }`;
  assert.ok(
    analyze('apps/api/src/x.ts', code).findings.some(
      (f) => f.rule === 'complexity/function',
    ),
  );
  assert.ok(
    !analyze('apps/api/src/x.spec.ts', code).findings.some(
      (f) => f.rule === 'complexity/function',
    ),
  );
});
