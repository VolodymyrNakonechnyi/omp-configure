import type { TSESTree } from '@typescript-eslint/typescript-estree';
import { keyName, text, walk, type Node, type SourceFile } from './tree.ts';

export const HTTP_DECORATORS: Record<string, string> = {
  Get: 'GET',
  Post: 'POST',
  Put: 'PUT',
  Patch: 'PATCH',
  Delete: 'DELETE',
  All: 'ALL',
};

export const MUTATING = new Set(['POST', 'PUT', 'PATCH', 'DELETE', 'ALL']);

export interface Decorator {
  name: string;
  args: string[];
  line: number;
}

export interface ServiceCall {
  target: string;
  method: string;
  args: string[];
  line: number;
}

export interface Route {
  file: string;
  line: number;
  controller: string;
  handler: string;
  method: string;
  path: string;
  auth: 'public' | 'authenticated';
  guards: string[];
  throttle: 'default' | 'skipped' | 'partly-skipped' | 'custom';
  currentUser: string[];
  calls: ServiceCall[];
}

export function decorators(
  file: SourceFile,
  list: readonly TSESTree.Decorator[] | undefined,
): Decorator[] {
  return (list ?? []).flatMap((d) => {
    const expr = d.expression;
    if (expr.type === 'CallExpression' && expr.callee.type === 'Identifier')
      return [
        {
          name: expr.callee.name,
          args: expr.arguments.map((a) => text(file, a)),
          line: d.loc.start.line,
        },
      ];
    if (expr.type === 'Identifier')
      return [{ name: expr.name, args: [], line: d.loc.start.line }];
    return [];
  });
}

function literal(arg: string | undefined): string {
  if (!arg) return '';
  const m = /^['"`](.*)['"`]$/.exec(arg.trim());
  return m ? m[1] : `{${arg}}`;
}

function joinPath(prefix: string, path: string): string {
  const parts = [prefix, path].filter(Boolean).join('/');
  return '/' + parts.replace(/\/+/g, '/').replace(/^\/|\/$/g, '');
}

function throttleOf(list: Decorator[]): Route['throttle'] | undefined {
  const skip = list.find((d) => d.name === 'SkipThrottle');
  if (skip)
    return skip.args.length === 0 ||
      /^\{\s*default\s*:\s*true/.test(skip.args[0])
      ? 'skipped'
      : 'partly-skipped';
  if (list.some((d) => d.name === 'Throttle')) return 'custom';
  return undefined;
}

function serviceCalls(
  file: SourceFile,
  body: Node | null | undefined,
): ServiceCall[] {
  if (!body) return [];
  const calls: ServiceCall[] = [];
  walk(body, (node) => {
    if (
      node.type !== 'CallExpression' ||
      node.callee.type !== 'MemberExpression'
    )
      return;
    const target = node.callee.object;
    if (
      target.type === 'MemberExpression' &&
      target.object.type === 'ThisExpression'
    ) {
      calls.push({
        target: keyName(target.property),
        method: keyName(node.callee.property),
        args: node.arguments.map((a) => text(file, a)),
        line: node.loc.start.line,
      });
    }
  });
  return calls;
}

export function extractRoutes(file: SourceFile): Route[] {
  const routes: Route[] = [];
  walk(file.ast, (node) => {
    if (node.type !== 'ClassDeclaration' || !node.id) return;
    const classDecorators = decorators(file, node.decorators);
    const controller = classDecorators.find((d) => d.name === 'Controller');
    if (!controller) return;
    const prefix = literal(controller.args[0]);
    const classPublic = classDecorators.some((d) => d.name === 'Public');
    const classGuards = classDecorators
      .filter((d) => d.name === 'UseGuards')
      .flatMap((d) => d.args);
    const classThrottle = throttleOf(classDecorators);
    for (const member of node.body.body) {
      if (member.type !== 'MethodDefinition') continue;
      const methodDecorators = decorators(file, member.decorators);
      const http = methodDecorators.find((d) => d.name in HTTP_DECORATORS);
      if (!http) continue;
      const isPublic = methodDecorators.some((d) => d.name === 'Authenticate')
        ? false
        : methodDecorators.some((d) => d.name === 'Public') || classPublic;
      const params = member.value.params.flatMap((p) => {
        const target = p.type === 'TSParameterProperty' ? p.parameter : p;
        const decos = decorators(
          file,
          (target as TSESTree.Parameter & { decorators?: TSESTree.Decorator[] })
            .decorators,
        );
        if (!decos.some((d) => d.name === 'CurrentUser')) return [];
        const id =
          target.type === 'Identifier'
            ? target.name
            : target.type === 'AssignmentPattern' &&
                target.left.type === 'Identifier'
              ? target.left.name
              : text(file, target as Node);
        return [id];
      });
      routes.push({
        file: file.path,
        line: http.line,
        controller: node.id.name,
        handler: keyName(member.key),
        method: HTTP_DECORATORS[http.name],
        path: joinPath(prefix, literal(http.args[0])),
        auth: isPublic ? 'public' : 'authenticated',
        guards: [
          ...classGuards,
          ...methodDecorators
            .filter((d) => d.name === 'UseGuards')
            .flatMap((d) => d.args),
        ],
        throttle: throttleOf(methodDecorators) ?? classThrottle ?? 'default',
        currentUser: params,
        calls: serviceCalls(file, member.value.body),
      });
    }
  });
  return routes;
}
