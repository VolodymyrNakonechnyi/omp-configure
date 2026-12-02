import type { TSESTree } from '@typescript-eslint/typescript-estree';
import {
  children,
  functionName,
  isFunction,
  walk,
  type FunctionNode,
  type Node,
  type SourceFile,
} from './tree.ts';

export interface FunctionMetrics {
  name: string;
  line: number;
  endLine: number;
  lines: number;
  params: number;
  statements: number;
  cyclomatic: number;
  cognitive: number;
  nesting: number;
}

export interface FileMetrics {
  sloc: number;
  functions: number;
  classes: number;
  exports: number;
  anyTypes: number;
  nonNullAssertions: number;
  typeAssertions: number;
  tsIgnores: number;
  maxCyclomatic: number;
  maxCognitive: number;
  meanCyclomatic: number;
}

const LOGICAL_ASSIGN = new Set(['&&=', '||=', '??=']);

export function cyclomatic(fn: FunctionNode): number {
  let value = 1;
  const visit = (node: Node): void => {
    switch (node.type) {
      case 'IfStatement':
      case 'ConditionalExpression':
      case 'ForStatement':
      case 'ForInStatement':
      case 'ForOfStatement':
      case 'WhileStatement':
      case 'DoWhileStatement':
      case 'CatchClause':
      case 'LogicalExpression':
        value += 1;
        break;
      case 'AssignmentPattern':
        value += 1;
        break;
      case 'SwitchCase':
        if (node.test) value += 1;
        break;
      case 'AssignmentExpression':
        if (LOGICAL_ASSIGN.has(node.operator)) value += 1;
        break;
      case 'MemberExpression':
      case 'CallExpression':
        if (node.optional) value += 1;
        break;
    }
    for (const child of children(node)) if (!isFunction(child)) visit(child);
  };
  for (const param of fn.params) visit(param);
  visit(fn.body);
  return value;
}

function logicalSequences(node: TSESTree.LogicalExpression): number {
  const operators: string[] = [];
  const flatten = (n: Node): void => {
    if (n.type === 'LogicalExpression') {
      flatten(n.left);
      operators.push(n.operator);
      flatten(n.right);
    }
  };
  flatten(node);
  let sequences = 0;
  operators.forEach((op, i) => {
    if (i === 0 || operators[i - 1] !== op) sequences += 1;
  });
  return sequences;
}

export function cognitive(fn: FunctionNode): number {
  let value = 0;
  const visit = (node: Node, nesting: number, parent?: Node): void => {
    switch (node.type) {
      case 'IfStatement': {
        const elseIf =
          parent?.type === 'IfStatement' && parent.alternate === node;
        value += elseIf ? 1 : 1 + nesting;
        visit(node.test, nesting, node);
        visit(node.consequent, nesting + 1, node);
        if (node.alternate) {
          if (node.alternate.type === 'IfStatement')
            visit(node.alternate, nesting, node);
          else {
            value += 1;
            visit(node.alternate, nesting + 1, node);
          }
        }
        return;
      }
      case 'ConditionalExpression':
      case 'SwitchStatement':
      case 'ForStatement':
      case 'ForInStatement':
      case 'ForOfStatement':
      case 'WhileStatement':
      case 'DoWhileStatement':
      case 'CatchClause':
        value += 1 + nesting;
        for (const child of children(node)) visit(child, nesting + 1, node);
        return;
      case 'LogicalExpression':
        if (parent?.type !== 'LogicalExpression')
          value += logicalSequences(node);
        break;
      case 'BreakStatement':
      case 'ContinueStatement':
        if (node.label) value += 1;
        break;
    }
    if (isFunction(node)) {
      for (const child of children(node)) visit(child, nesting + 1, node);
      return;
    }
    for (const child of children(node)) visit(child, nesting, node);
  };
  visit(fn.body, 0, fn);
  return value;
}

const NESTING = new Set([
  'IfStatement',
  'ForStatement',
  'ForInStatement',
  'ForOfStatement',
  'WhileStatement',
  'DoWhileStatement',
  'SwitchStatement',
  'TryStatement',
  'CatchClause',
]);

export function nesting(fn: FunctionNode): number {
  let max = 0;
  const visit = (node: Node, depth: number): void => {
    const next =
      NESTING.has(node.type) && !(node.type === 'CatchClause')
        ? depth + 1
        : depth;
    max = Math.max(max, next);
    for (const child of children(node))
      if (!isFunction(child)) visit(child, next);
  };
  visit(fn.body, 0);
  return max;
}

function statements(fn: FunctionNode): number {
  let count = 0;
  const visit = (node: Node): void => {
    if (node.type.endsWith('Statement') && node.type !== 'BlockStatement')
      count += 1;
    if (node.type === 'VariableDeclaration') count += 1;
    for (const child of children(node)) if (!isFunction(child)) visit(child);
  };
  visit(fn.body);
  return fn.body.type === 'BlockStatement' ? count : Math.max(count, 1);
}

export function measureFunctions(file: SourceFile): FunctionMetrics[] {
  const out: FunctionMetrics[] = [];
  walk(file.ast, (node, parents) => {
    if (!isFunction(node)) return;
    out.push({
      name: functionName(node, parents),
      line: node.loc.start.line,
      endLine: node.loc.end.line,
      lines: node.loc.end.line - node.loc.start.line + 1,
      params: node.params.length,
      statements: statements(node),
      cyclomatic: cyclomatic(node),
      cognitive: cognitive(node),
      nesting: nesting(node),
    });
  });
  return out;
}

export function measureFile(
  file: SourceFile,
  functions: FunctionMetrics[],
): FileMetrics {
  const codeLines = new Set<number>();
  for (const token of file.ast.tokens ?? []) {
    for (let line = token.loc.start.line; line <= token.loc.end.line; line += 1)
      codeLines.add(line);
  }
  let classes = 0;
  let exportsCount = 0;
  let anyTypes = 0;
  let nonNull = 0;
  let assertions = 0;
  walk(file.ast, (node) => {
    if (node.type === 'ClassDeclaration' || node.type === 'ClassExpression')
      classes += 1;
    if (
      node.type === 'ExportNamedDeclaration' ||
      node.type === 'ExportDefaultDeclaration' ||
      node.type === 'ExportAllDeclaration'
    )
      exportsCount += 1;
    if (node.type === 'TSAnyKeyword') anyTypes += 1;
    if (node.type === 'TSNonNullExpression') nonNull += 1;
    if (
      (node.type === 'TSAsExpression' || node.type === 'TSTypeAssertion') &&
      !(
        node.typeAnnotation.type === 'TSTypeReference' &&
        node.typeAnnotation.typeName.type === 'Identifier' &&
        node.typeAnnotation.typeName.name === 'const'
      )
    )
      assertions += 1;
  });
  const tsIgnores = (file.ast.comments ?? []).filter((c) =>
    /@ts-(ignore|expect-error|nocheck)/.test(c.value),
  ).length;
  const cc = functions.map((f) => f.cyclomatic);
  return {
    sloc: codeLines.size,
    functions: functions.length,
    classes,
    exports: exportsCount,
    anyTypes,
    nonNullAssertions: nonNull,
    typeAssertions: assertions,
    tsIgnores,
    maxCyclomatic: cc.length ? Math.max(...cc) : 0,
    maxCognitive: functions.length
      ? Math.max(...functions.map((f) => f.cognitive))
      : 0,
    meanCyclomatic: cc.length ? cc.reduce((a, b) => a + b, 0) / cc.length : 0,
  };
}
