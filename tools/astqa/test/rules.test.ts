import assert from 'node:assert/strict';
import { test } from 'node:test';
import { rules } from './helpers.ts';

const has = (path: string, code: string, rule: string) =>
  rules(path, code).includes(rule);

test('sql-raw-interpolation: template with a value is reported, a constant is not', () => {
  assert.ok(
    has(
      'apps/api/src/db/utils.ts',
      "sql.raw(`'${v}'`)",
      'security/sql-raw-interpolation',
    ),
  );
  assert.ok(
    has(
      'apps/api/src/db/utils.ts',
      'sql.raw(name)',
      'security/sql-raw-interpolation',
    ),
  );
  assert.ok(
    !has(
      'apps/api/src/db/utils.ts',
      "sql.raw('NOW()')",
      'security/sql-raw-interpolation',
    ),
  );
  assert.ok(
    !has(
      'apps/api/src/db/utils.ts',
      'sql.raw(`NOW()`)',
      'security/sql-raw-interpolation',
    ),
  );
});

test('money-as-number: Number() and unary plus of money fields, not of other values', () => {
  assert.ok(
    has(
      'apps/api/src/lots/lots.service.ts',
      'const m = Number(lot.startPrice);',
      'domain/money-as-number',
    ),
  );
  assert.ok(
    has(
      'apps/api/src/lots/lots.service.ts',
      'const m = +amount;',
      'domain/money-as-number',
    ),
  );
  assert.ok(
    !has(
      'apps/api/src/lots/lots.service.ts',
      'const m = Number(value);',
      'domain/money-as-number',
    ),
  );
  assert.ok(
    !has(
      'apps/client/src/x.ts',
      'const m = Number(lot.amount);',
      'domain/money-as-number',
    ),
  );
});

test('status-write-outside-state: allowed inside changeStatus only', () => {
  const direct =
    'class S { async publish(id) { await db.update(lots).set({ status: LOT_STATUS.PUBLISHED }); } }';
  const store =
    'class S { async changeStatus(id, from, to) { await db.update(lots).set({ status: to }); } }';
  assert.ok(
    has(
      'apps/api/src/lots/lots.service.ts',
      direct,
      'domain/status-write-outside-state',
    ),
  );
  assert.ok(
    !has(
      'apps/api/src/lots/lots.service.ts',
      store,
      'domain/status-write-outside-state',
    ),
  );
  assert.ok(
    !has(
      'apps/api/src/lots/lots.service.ts',
      'const row = { status: 1 };',
      'domain/status-write-outside-state',
    ),
  );
});

test('single-role-check: role compared with one ROLE constant in a guard', () => {
  assert.ok(
    has(
      'apps/api/src/common/guards/admin.guard.ts',
      'if (user?.role !== ROLE.ADMIN) throw x;',
      'security/single-role-check',
    ),
  );
  assert.ok(
    !has(
      'apps/api/src/common/guards/moderator.guard.ts',
      'if (!ROLES_THAT_MODERATE.includes(user.role)) throw x;',
      'security/single-role-check',
    ),
  );
});

test('moderation-without-actor: action methods must take the user', () => {
  assert.ok(
    has(
      'apps/api/src/lots/lots.service.ts',
      'class L { async approveLot(id: string) {} }',
      'domain/moderation-without-actor',
    ),
  );
  assert.ok(
    !has(
      'apps/api/src/lots/lots.service.ts',
      'class L { async approveLot(id: string, user: PublicUser) {} }',
      'domain/moderation-without-actor',
    ),
  );
  assert.ok(
    !has(
      'apps/api/src/lots/lots.service.ts',
      'class L { async approval(id: string) {} }',
      'domain/moderation-without-actor',
    ),
  );
});

test('placeholder-spec: only toBeDefined() or an empty body', () => {
  assert.ok(
    has(
      'apps/api/src/x.spec.ts',
      "it('should be defined', () => { expect(service).toBeDefined(); });",
      'test/placeholder-spec',
    ),
  );
  assert.ok(
    has(
      'apps/api/src/x.spec.ts',
      "it('todo', () => {});",
      'test/placeholder-spec',
    ),
  );
  assert.ok(
    !has(
      'apps/api/src/x.spec.ts',
      "it('approves', async () => { expect(await s.approve()).toBe(1); });",
      'test/placeholder-spec',
    ),
  );
});

test('react rules: fetch outside api/queries, inline query keys', () => {
  assert.ok(
    has(
      'apps/client/src/SignIn.tsx',
      "function SignIn() { fetch('/x'); }",
      'react/fetch-in-component',
    ),
  );
  assert.ok(
    !has(
      'apps/client/src/api.ts',
      "export function request() { return fetch('/x'); }",
      'react/fetch-in-component',
    ),
  );
  assert.ok(
    has(
      'apps/admin/src/queries.ts',
      "client.removeQueries({ queryKey: ['admin'] });",
      'react/inline-query-key',
    ),
  );
  assert.ok(
    !has(
      'apps/admin/src/queries.ts',
      'client.removeQueries({ queryKey: adminKeys.me });',
      'react/inline-query-key',
    ),
  );
});

test('hand-validation-in-controller: only checks of request inputs, not of service results', () => {
  const ctl = 'apps/api/src/a.controller.ts';
  assert.ok(
    has(
      ctl,
      "class C { m(@Body() body: Dto) { if (!body.email) throw new BadRequestException('x'); } }",
      'api/hand-validation-in-controller',
    ),
  );
  assert.ok(
    has(
      ctl,
      "class C { m(@Query() { page }: Dto) { if (page < 1) throw new BadRequestException('x'); } }",
      'api/hand-validation-in-controller',
    ),
  );
  assert.ok(
    !has(
      ctl,
      "class C { async m(@Body() body: Dto) { const ok = await s.verify(body.token); if (!ok) throw new BadRequestException('x'); } }",
      'api/hand-validation-in-controller',
    ),
  );
  assert.ok(
    has(
      ctl,
      'class C { m(b) { return schema.parse(b); } }',
      'api/hand-validation-in-controller',
    ),
  );
  assert.ok(
    !has(
      'apps/api/src/a.service.ts',
      "class C { m(@Body() body: Dto) { if (!body.email) throw new BadRequestException('x'); } }",
      'api/hand-validation-in-controller',
    ),
  );
});
