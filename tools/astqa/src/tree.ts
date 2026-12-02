import { parse, type TSESTree } from '@typescript-eslint/typescript-estree';
import { visitorKeys } from '@typescript-eslint/visitor-keys';

export type Node = TSESTree.Node;
export type Program = TSESTree.Program;

export interface SourceFile {
  path: string;
  code: string;
  ast: Program;
  lines: string[];
}

export function parseSource(path: string, code: string): SourceFile {
  const ast = parse(code, {
    loc: true,
    range: true,
    comment: true,
    tokens: true,
    jsx: path.endsWith('.tsx'),
  });
  return { path, code, ast, lines: code.split('\n') };
}

export const keys = visitorKeys as Record<string, readonly string[]>;

export function children(node: Node): Node[] {
  const out: Node[] = [];
  const record = node as unknown as Record<string, unknown>;
  for (const key of keys[node.type] ?? []) {
    const value = record[key];
    if (Array.isArray(value)) {
      for (const item of value)
        if (item && typeof (item as Node).type === 'string') out.push(item);
    } else if (value && typeof (value as Node).type === 'string') {
      out.push(value as Node);
    }
  }
  return out;
}

export function walk(
  root: Node,
  enter: (node: Node, parents: readonly Node[]) => void,
  leave?: (node: Node, parents: readonly Node[]) => void,
): void {
  const parents: Node[] = [];
  const visit = (node: Node): void => {
    enter(node, parents);
    parents.push(node);
    for (const child of children(node)) visit(child);
    parents.pop();
    leave?.(node, parents);
  };
  visit(root);
}

export const FUNCTION_TYPES = new Set([
  'FunctionDeclaration',
  'FunctionExpression',
  'ArrowFunctionExpression',
]);

export type FunctionNode =
  | TSESTree.FunctionDeclaration
  | TSESTree.FunctionExpression
  | TSESTree.ArrowFunctionExpression;

export function isFunction(node: Node): node is FunctionNode {
  return FUNCTION_TYPES.has(node.type);
}

export function keyName(key: Node): string {
  if (key.type === 'Identifier') return key.name;
  if (key.type === 'PrivateIdentifier') return `#${key.name}`;
  if (key.type === 'Literal') return String(key.value);
  return '[computed]';
}

export function functionName(
  fn: FunctionNode,
  parents: readonly Node[],
): string {
  if (fn.type !== 'ArrowFunctionExpression' && fn.id) return fn.id.name;
  const parent = parents[parents.length - 1];
  if (!parent) return '<anonymous>';
  if (
    parent.type === 'MethodDefinition' ||
    parent.type === 'Property' ||
    parent.type === 'PropertyDefinition'
  ) {
    const owner = parents.findLast(
      (p) => p.type === 'ClassDeclaration' || p.type === 'ClassExpression',
    );
    const cls = owner && 'id' in owner && owner.id ? `${owner.id.name}.` : '';
    return cls + keyName(parent.key);
  }
  if (parent.type === 'VariableDeclarator' && parent.id.type === 'Identifier')
    return parent.id.name;
  if (parent.type === 'CallExpression') {
    const callee = parent.callee;
    const name =
      callee.type === 'Identifier'
        ? callee.name
        : callee.type === 'MemberExpression'
          ? keyName(callee.property)
          : 'call';
    const first = parent.arguments[0];
    const label =
      first && first.type === 'Literal' && typeof first.value === 'string'
        ? ` '${first.value}'`
        : '';
    return `<${name}${label} callback>`;
  }
  return '<anonymous>';
}

export function text(file: SourceFile, node: Node): string {
  return file.code.slice(node.range[0], node.range[1]);
}

export function snippet(file: SourceFile, line: number): string {
  return (file.lines[line - 1] ?? '').trim().slice(0, 160);
}
