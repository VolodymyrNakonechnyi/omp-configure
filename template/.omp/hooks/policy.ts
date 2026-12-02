import { existsSync, readFileSync } from 'node:fs';
import { isAbsolute, relative, resolve } from 'node:path';

export interface Verdict {
  block: true;
  reason: string;
}

export function projectPath(root: string, file: string): string {
  const absolute = isAbsolute(file) ? file : resolve(root, file);
  return relative(root, absolute).split('\\').join('/');
}

export function editedPaths(
  toolName: string,
  input: Record<string, unknown>,
): string[] {
  if (!['edit', 'write', 'ast_edit', 'notebook'].includes(toolName)) return [];
  const paths = new Set<string>();
  for (const key of ['path', 'file_path', 'notebook_path']) {
    const value = input[key];
    if (typeof value === 'string' && value)
      paths.add(value.replace(/^\[|#[^\]]*\]$/g, ''));
  }
  const text = typeof input.input === 'string' ? input.input : '';
  for (const [, file] of text.matchAll(
    /^\*\*\* (?:Edit|Add|Delete) File:\s*(.+)$/gm,
  ))
    paths.add(file.trim());
  return [...paths];
}

export function protectedPaths(root: string): [string, string][] {
  const file = resolve(root, '.omp/protected-paths.txt');
  if (!existsSync(file)) return [];
  return readFileSync(file, 'utf8')
    .split('\n')
    .map((line) => line.trim())
    .filter((line) => line && !line.startsWith('#'))
    .map((line) => {
      const [prefix, ...reason] = line.split('|');
      return [
        prefix.trim(),
        reason.join('|').trim() || `${prefix.trim()} is generated`,
      ];
    });
}

export function checkPath(root: string, file: string): Verdict | undefined {
  const path = projectPath(root, file);
  if (path.startsWith('..')) return undefined;
  if (/(^|\/)\.env(\.|$)/.test(path) && !path.endsWith('.env.example')) {
    return {
      block: true,
      reason: `${path} holds secrets; edit .env.example and let the developer copy values by hand.`,
    };
  }
  for (const [prefix, reason] of protectedPaths(root)) {
    if (path.startsWith(prefix)) return { block: true, reason };
  }
  if (/(^|\/)(pnpm-lock\.yaml|package-lock\.json)$/.test(path)) {
    return {
      block: true,
      reason:
        'Lockfiles change through `pnpm add` / `pnpm install`, not by editing.',
    };
  }
  if (
    path === 'CLAUDE.md' ||
    path === '.mcp.json' ||
    path === '.claude/settings.json' ||
    path.startsWith('.claude/agents/')
  ) {
    return {
      block: true,
      reason: `${path} is generated for Claude Code from .omp/; change .omp/ and run \`pnpm ai:claude\`.`,
    };
  }
  if (path.startsWith('docs/ai/CATALOG.md')) {
    return {
      block: true,
      reason:
        'docs/ai/CATALOG.md is generated: change the source under .omp and run `pnpm ai:catalog`.',
    };
  }
  const absolute = resolve(root, path);
  if (
    path.endsWith('.pen') &&
    existsSync(absolute) &&
    !readFileSync(absolute, 'utf8').includes('"version"')
  ) {
    return { block: true, reason: `${path} is not a Pencil document.` };
  }
  return undefined;
}

const BASH_RULES: [RegExp, string][] = [
  [
    /git\s+push\b[^\n]*\b(origin\s+)?(HEAD:)?main\b/,
    'Pushing to main is not allowed; push a branch and open a pull request.',
  ],
  [
    /git\s+push\b[^\n]*--force(?!-with-lease)/,
    'Use --force-with-lease, and only on your own branch.',
  ],
  [
    /--no-verify\b/,
    'Hooks (lint-staged, typecheck, commitlint) must run; fix the failure instead of skipping it.',
  ],
  [
    /git\s+reset\s+--hard\b/,
    'git reset --hard discards work; use git stash or a new branch.',
  ],
  [
    /git\s+clean\s+-[a-z]*f/,
    'git clean -f deletes untracked files; list them with git clean -n and ask first.',
  ],
  [
    /\brm\s+-[a-z]*r[a-z]*\s+(?!(\.\/)?(dist|node_modules|coverage|\.quality|\.cache|apps\/[a-z]+\/dist)(\/|\s|$))/,
    'Recursive delete outside dist/node_modules/coverage/.cache needs a human.',
  ],
  [
    /\b(cat|less|head|tail|grep|sed|awk)\b[^\n|;]*\.env(\s|$)/,
    'Do not print .env files; read .env.example.',
  ],
  [
    /docker\s+(rm|stop|kill)\b[^\n]*\b(bullmq-postgres|bullmq-mailpit)\b/,
    'Those containers belong to another project.',
  ],
];

export function checkBash(command: string): Verdict | undefined {
  for (const [pattern, reason] of BASH_RULES) {
    if (pattern.test(command)) return { block: true, reason };
  }
  return undefined;
}

export const FORMATTABLE = /\.(ts|tsx|js|mjs|cjs|json|md|css|html|ya?ml)$/;
export const NOT_FORMATTED =
  /^(apps\/api\/drizzle|node_modules|dist|\.cache)\//;
