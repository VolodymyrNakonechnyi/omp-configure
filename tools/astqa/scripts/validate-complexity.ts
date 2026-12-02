import { createRequire } from 'node:module';
import { join } from 'node:path';
import { analyzeSource } from '../src/engine.ts';
import { gitRoot, projectFiles, readSource } from '../src/project.ts';

const root = gitRoot(process.cwd());
const require = createRequire(join(root, 'apps/api/package.json'));
const { Linter } = require('eslint') as typeof import('eslint');
const tseslint = require('typescript-eslint');

const linter = new Linter({ configType: 'flat' });
const config = [
  {
    files: ['**/*.ts', '**/*.tsx'],
    languageOptions: {
      parser: tseslint.parser,
      parserOptions: { ecmaFeatures: { jsx: true } },
    },
    rules: { complexity: ['error', { max: 0 }] },
  },
];

const only = process.argv[2];
let pairs = 0;
let equal = 0;
const diffs: string[] = [];
for (const path of only ? [only] : projectFiles(root)) {
  const file = readSource(root, path);
  if (!file) continue;
  const ours = analyzeSource(file).functions;
  const messages = linter.verify(file.code, config, { filename: path });
  for (const m of messages) {
    const hit = /complexity of (\d+)/.exec(m.message);
    if (!hit) continue;
    const eslint = Number(hit[1]);
    const mine =
      ours.find(
        (f) =>
          f.line === m.line &&
          Math.abs(f.endLine - (m.endLine ?? f.endLine)) <= 0,
      ) ?? ours.find((f) => f.line === m.line);
    if (!mine) continue;
    pairs += 1;
    if (mine.cyclomatic === eslint) equal += 1;
    else
      diffs.push(
        `${path}:${m.line} ${mine.name} astqa ${mine.cyclomatic} eslint ${eslint}`,
      );
  }
}
process.stdout.write(
  `${pairs} functions, equal ${equal} (${((100 * equal) / Math.max(pairs, 1)).toFixed(1)} %)\n${diffs.slice(0, 20).join('\n')}\n`,
);
