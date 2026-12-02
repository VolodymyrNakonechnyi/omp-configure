import { existsSync, readFileSync } from 'node:fs';
import { join } from 'node:path';

interface AstqaConfig {
  scope?: string;
  aliases?: Record<string, string>;
}

function load(): AstqaConfig {
  const file = process.env.ASTQA_CONFIG ?? join(process.cwd(), 'astqa.json');
  return existsSync(file)
    ? (JSON.parse(readFileSync(file, 'utf8')) as AstqaConfig)
    : {};
}

const config = load();

export const SCOPE = new RegExp(
  config.scope ?? '^(apps|packages)/[^/]+/(src|test)/.*\\.tsx?$',
);

export const ALIASES: Record<string, string> = config.aliases ?? {
  '@app/contracts': 'packages/shared/src/index.ts',
};
