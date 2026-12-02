import assert from 'node:assert/strict';
import { test } from 'node:test';
import { analyze } from './helpers.ts';

const CONTROLLER = `
@SkipThrottle()
@Controller('lots')
export class LotsController {
  constructor(private readonly lotsService: LotsService) {}

  @Get()
  @Public()
  list() { return this.lotsService.list(); }

  @Post(':id/approve')
  @Authenticate()
  @UseGuards(AdminGuard)
  approve(@Param() { id }: Dto) { return this.lotsService.approveLot(id); }

  @Post(':id/submit')
  @Throttle({ default: { limit: 3, ttl: 60 } })
  submit(@Param() { id }: Dto, @CurrentUser() user: PublicUser) { return this.lotsService.submitLot(id, user); }

  @Get('secret')
  @Public()
  @UseGuards(AdminGuard)
  secret() { return 1; }
}`;

test('route table: path, auth, guards, throttle, actor and service calls', () => {
  const { routes } = analyze(
    'apps/api/src/lots/lots.controller.ts',
    CONTROLLER,
  );
  const byPath = Object.fromEntries(
    routes.map((r) => [`${r.method} ${r.path}`, r]),
  );
  assert.deepEqual(Object.keys(byPath), [
    'GET /lots',
    'POST /lots/:id/approve',
    'POST /lots/:id/submit',
    'GET /lots/secret',
  ]);
  assert.equal(byPath['GET /lots'].auth, 'public');
  assert.equal(byPath['POST /lots/:id/approve'].auth, 'authenticated');
  assert.deepEqual(byPath['POST /lots/:id/approve'].guards, ['AdminGuard']);
  assert.equal(byPath['POST /lots/:id/approve'].throttle, 'skipped');
  assert.equal(byPath['POST /lots/:id/submit'].throttle, 'custom');
  assert.deepEqual(byPath['POST /lots/:id/submit'].currentUser, ['user']);
  assert.deepEqual(byPath['POST /lots/:id/submit'].calls[0], {
    target: 'lotsService',
    method: 'submitLot',
    args: ['id', 'user'],
    line: 18,
  });
});

test('route rules: skipped throttle on mutations, guarded public route, actor not forwarded', () => {
  const findings = analyze(
    'apps/api/src/lots/lots.controller.ts',
    CONTROLLER,
  ).findings;
  const of = (rule: string) =>
    findings.filter((f) => f.rule === rule).map((f) => f.scope);
  assert.deepEqual(of('api/mutation-skips-throttle'), [
    'LotsController.approve',
  ]);
  assert.deepEqual(of('api/guarded-route-is-public'), [
    'LotsController.secret',
  ]);
  assert.deepEqual(of('api/actor-not-forwarded'), ['LotsController.approve']);
});

test('@Authenticate() on a method overrides @Public() on the class', () => {
  const { routes } = analyze(
    'apps/api/src/a.controller.ts',
    `@Public() @Controller('a') class A { @Get() @Authenticate() me() {} @Get('b') open() {} }`,
  );
  assert.deepEqual(
    routes.map((r) => r.auth),
    ['authenticated', 'public'],
  );
});
