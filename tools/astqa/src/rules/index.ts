import type { TSESTree } from '@typescript-eslint/typescript-estree';
import { children, keyName, text, type Node } from '../tree.ts';
import { MUTATING } from '../routes.ts';
import type { Rule } from './types.ts';

const MONEY =
  /^(amount|startPrice|minBidStep|currentPrice|soldPrice|price|minimum)$/;

function lastName(node: Node): string | null {
  if (node.type === 'Identifier') return node.name;
  if (node.type === 'MemberExpression') return keyName(node.property);
  return null;
}

function enclosingMethod(ancestors: readonly Node[]): string | null {
  const method = ancestors.findLast((a) => a.type === 'MethodDefinition');
  return method && method.type === 'MethodDefinition'
    ? keyName(method.key)
    : null;
}

const INPUT_DECORATORS = new Set(['Body', 'Query', 'Param', 'Headers']);

function requestInputs(method: TSESTree.MethodDefinition): Set<string> {
  const names = new Set<string>();
  for (const param of method.value.params) {
    const target =
      param.type === 'TSParameterProperty' ? param.parameter : param;
    const decorated =
      (target as { decorators?: TSESTree.Decorator[] }).decorators ?? [];
    const input = decorated.some(
      (d) =>
        d.expression.type === 'CallExpression' &&
        d.expression.callee.type === 'Identifier' &&
        INPUT_DECORATORS.has(d.expression.callee.name),
    );
    if (!input) continue;
    if (target.type === 'Identifier') names.add(target.name);
    if (target.type === 'ObjectPattern')
      for (const prop of target.properties)
        if (prop.type === 'Property' && prop.value.type === 'Identifier')
          names.add(prop.value.name);
  }
  return names;
}

function identifiers(node: Node): string[] {
  const out: string[] = [];
  const visit = (n: Node): void => {
    if (n.type === 'Identifier') out.push(n.name);
    if (n.type === 'MemberExpression') {
      visit(n.object);
      return;
    }
    for (const child of children(n)) visit(child);
  };
  visit(node);
  return out;
}

export const RULES: Rule[] = [
  {
    id: 'security/sql-raw-interpolation',
    severity: 'high',
    cwe: 'CWE-89',
    description:
      'sql.raw() receives a value built at run time, so it reaches the query unescaped',
    fix: 'pass the value as a parameter (sql`${value}`) or use inArray()/eq() from drizzle-orm',
    files: /^apps\/api\//,
    listeners: (ctx) => ({
      "CallExpression[callee.object.name='sql'][callee.property.name='raw']"(
        node,
      ) {
        const call = node as TSESTree.CallExpression;
        const arg = call.arguments[0];
        if (
          !arg ||
          arg.type === 'Literal' ||
          (arg.type === 'TemplateLiteral' && arg.expressions.length === 0)
        )
          return;
        ctx.report(
          node,
          `sql.raw(${text(ctx.file, arg).slice(0, 40)}) builds SQL from a run-time value`,
        );
      },
    }),
  },
  {
    id: 'domain/money-as-number',
    severity: 'medium',
    cwe: 'CWE-681',
    description:
      'a money field (numeric(12,2) string) is converted to a JavaScript float before comparison or arithmetic',
    fix: 'compare in SQL or convert to integer cents (BigInt) first',
    files: /^apps\/api\//,
    listeners: (ctx) => ({
      "CallExpression[callee.type='Identifier'][callee.name=/^(Number|parseFloat|parseInt)$/]"(
        node,
      ) {
        const arg = (node as TSESTree.CallExpression).arguments[0];
        const name = arg && lastName(arg);
        if (name && MONEY.test(name))
          ctx.report(node, `${text(ctx.file, node)} turns money into a float`);
      },
      "UnaryExpression[operator='+']"(node) {
        const name = lastName((node as TSESTree.UnaryExpression).argument);
        if (name && MONEY.test(name))
          ctx.report(node, `${text(ctx.file, node)} turns money into a float`);
      },
    }),
  },
  {
    id: 'domain/status-write-outside-state',
    severity: 'medium',
    description:
      'lot status written by update(lots).set() instead of through LotContext and the compare-and-set changeStatus()',
    fix: 'load LotContext and call the state action; only changeStatus() may write the column',
    files: /^apps\/api\/src\/(?!db\/seed)/,
    listeners: (ctx) => ({
      "CallExpression[callee.property.name='set'][callee.object.callee.property.name='update'][callee.object.arguments.0.name='lots'] > ObjectExpression > Property[key.name='status']"(
        node,
      ) {
        if (enclosingMethod(ctx.ancestors()) === 'changeStatus') return;
        ctx.report(node, `status written by .set() in ${ctx.scope()}`);
      },
    }),
  },
  {
    id: 'security/single-role-check',
    severity: 'low',
    cwe: 'CWE-285',
    description:
      'access decided by comparing the user role with one hard-coded role',
    fix: 'check membership in a role set exported from @app/contracts (e.g. ROLES_THAT_MODERATE.includes(role))',
    files: /^apps\/api\/src\/.*guard\.ts$/,
    listeners: (ctx) => ({
      'BinaryExpression[operator=/^(===|!==|==|!=)$/]'(node) {
        const b = node as TSESTree.BinaryExpression;
        const sides = [b.left, b.right].map((s) =>
          s.type === 'ChainExpression' ? s.expression : s,
        );
        const role = sides.some(
          (s) =>
            s.type === 'MemberExpression' && keyName(s.property) === 'role',
        );
        const constant = sides.some(
          (s) =>
            s.type === 'MemberExpression' &&
            s.object.type === 'Identifier' &&
            s.object.name === 'ROLE',
        );
        if (role && constant)
          ctx.report(
            node,
            `${text(ctx.file, node)} lets exactly one role through`,
          );
      },
    }),
  },
  {
    id: 'domain/moderation-without-actor',
    severity: 'medium',
    cwe: 'CWE-284',
    description:
      'a moderation action does not receive the acting user, so it cannot refuse self-moderation or record who decided',
    fix: 'pass the current user from the controller and reject when the actor is the seller',
    files: /^apps\/api\/src\/.*\.service\.ts$/,
    listeners: (ctx) => ({
      'MethodDefinition[key.name=/^(approve|reject|block|unblock)[A-Z]/]'(
        node,
      ) {
        const method = node as TSESTree.MethodDefinition;
        const hasActor = method.value.params.some((p) => {
          const id = p.type === 'TSParameterProperty' ? p.parameter : p;
          if (id.type !== 'Identifier') return false;
          const type = id.typeAnnotation
            ? text(ctx.file, id.typeAnnotation)
            : '';
          return (
            /user|actor|moderator/i.test(id.name) ||
            /PublicUser|User\b/.test(type)
          );
        });
        if (!hasActor)
          ctx.report(
            node,
            `${keyName(method.key)}(${method.value.params.map((p) => text(ctx.file, p)).join(', ')}) has no actor`,
          );
      },
    }),
  },
  {
    id: 'test/placeholder-spec',
    severity: 'low',
    description:
      'a test only asserts that the object exists, so it checks no behaviour',
    fix: 'replace with tests whose names quote the spec scenarios and assert outcomes',
    files: /\.spec\.tsx?$/,
    listeners: (ctx) => ({
      'CallExpression[callee.name=/^(it|test)$/]'(node) {
        const call = node as TSESTree.CallExpression;
        const fn = call.arguments[1];
        if (
          !fn ||
          (fn.type !== 'ArrowFunctionExpression' &&
            fn.type !== 'FunctionExpression') ||
          fn.body.type !== 'BlockStatement'
        )
          return;
        const body = fn.body.body;
        const only =
          body.length === 1 &&
          body[0].type === 'ExpressionStatement' &&
          body[0].expression.type === 'CallExpression' &&
          body[0].expression.callee.type === 'MemberExpression' &&
          keyName(body[0].expression.callee.property) === 'toBeDefined' &&
          body[0].expression.callee.object.type === 'CallExpression' &&
          body[0].expression.callee.object.callee.type === 'Identifier' &&
          body[0].expression.callee.object.callee.name === 'expect';
        if (body.length === 0 || only)
          ctx.report(
            node,
            `${text(ctx.file, call.arguments[0])} asserts nothing about behaviour`,
          );
      },
    }),
  },
  {
    id: 'react/fetch-in-component',
    severity: 'low',
    description:
      'fetch() called from a React module instead of a TanStack Query hook',
    fix: 'add a hook in src/queries.ts that uses request()',
    files: /^apps\/(client|admin)\/src\/(?!api\.ts$|queries\.ts$|api\/|lib\/)/,
    listeners: (ctx) => ({
      "CallExpression[callee.name='fetch']"(node) {
        ctx.report(node, `fetch() in ${ctx.scope()}`);
      },
    }),
  },
  {
    id: 'react/inline-query-key',
    severity: 'low',
    description:
      'TanStack Query key written inline instead of taken from the key factory',
    fix: 'use the key factory so invalidation reaches every variant',
    files: /^apps\/(client|admin)\/src\//,
    listeners: (ctx) => ({
      "Property[key.name='queryKey'][value.type='ArrayExpression']"(node) {
        ctx.report(
          node,
          `inline queryKey ${text(ctx.file, (node as TSESTree.Property).value).slice(0, 50)}`,
        );
      },
    }),
  },
  {
    id: 'api/hand-validation-in-controller',
    severity: 'low',
    description:
      'a controller validates input by hand instead of with a Zod schema in the decorator',
    fix: 'declare the schema in @app/contracts and pass it to @Body/@Query/@Param',
    files: /\.controller\.ts$/,
    listeners: (ctx) => ({
      "ThrowStatement > NewExpression[callee.name='BadRequestException']"(
        node,
      ) {
        const ancestors = ctx.ancestors();
        const method = ancestors.findLast((a) => a.type === 'MethodDefinition');
        const guard = ancestors.findLast((a) => a.type === 'IfStatement');
        if (
          method?.type !== 'MethodDefinition' ||
          guard?.type !== 'IfStatement'
        )
          return;
        const inputs = requestInputs(method);
        if (identifiers(guard.test).some((name) => inputs.has(name)))
          ctx.report(node, `request input checked by hand in ${ctx.scope()}`);
      },
      'CallExpression[callee.property.name=/^(parse|safeParse)$/]'(node) {
        ctx.report(
          node,
          `${text(ctx.file, (node as TSESTree.CallExpression).callee)}() in ${ctx.scope()}`,
        );
      },
    }),
  },
  {
    id: 'api/mutation-skips-throttle',
    severity: 'medium',
    cwe: 'CWE-770',
    description:
      'a state-changing route runs with the default throttler switched off',
    fix: 'remove @SkipThrottle() or set an explicit @Throttle({ default: { limit, ttl } })',
    routes: (route, report) => {
      if (MUTATING.has(route.method) && route.throttle === 'skipped')
        report(
          `${route.method} ${route.path} (${route.controller}.${route.handler}) is not rate limited`,
        );
    },
  },
  {
    id: 'api/guarded-route-is-public',
    severity: 'high',
    cwe: 'CWE-306',
    description:
      'a route has a role guard but is marked @Public(), so the guard sees no user',
    fix: 'add @Authenticate() to the handler',
    routes: (route, report) => {
      if (route.auth === 'public' && route.guards.length)
        report(
          `${route.method} ${route.path} is public but guarded by ${route.guards.join(', ')}`,
        );
    },
  },
  {
    id: 'api/actor-not-forwarded',
    severity: 'medium',
    cwe: 'CWE-284',
    description:
      'a role-guarded state-transition route (/:id/<action>) calls the service without the current user',
    fix: 'inject @CurrentUser() and pass it to the service so it can check ownership and record the actor',
    routes: (route, report) => {
      if (
        !MUTATING.has(route.method) ||
        !route.guards.length ||
        !/\/:[^/]+\/[a-z-]+$/.test(route.path)
      )
        return;
      const forwarded =
        route.currentUser.length > 0 &&
        route.calls.some((c) =>
          c.args.some((a) => route.currentUser.some((u) => a.includes(u))),
        );
      if (!forwarded)
        report(
          `${route.method} ${route.path} → ${route.calls.map((c) => `${c.target}.${c.method}`).join(', ') || 'no call'} without the acting user`,
        );
    },
  },
];

export const COMPLEXITY = {
  cyclomatic: 10,
  cognitive: 15,
  lines: 60,
  params: 5,
};
