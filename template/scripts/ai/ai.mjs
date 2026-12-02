#!/usr/bin/env node
import { execFileSync, spawnSync } from 'node:child_process';
import { cpSync, existsSync, mkdirSync, rmSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import {
  GENERATED,
  ROOT,
  agents,
  asList,
  commands,
  hooks,
  isDir,
  list,
  mcpServers,
  paths,
  read,
  rel,
  rules,
  skills,
  tools,
} from './lib.mjs';
import { syncClaude } from './claude.mjs';

const OMP_TOOLS = new Set([
  'read',
  'find',
  'grep',
  'glob',
  'bash',
  'edit',
  'write',
  'lsp',
  'ast_grep',
  'ast_edit',
  'web_search',
  'web_fetch',
  'browser',
  'task',
  'todo',
  'ask',
  'eval',
  'github',
]);
const BUILTIN_AGENTS = new Set([
  'scout',
  'task',
  'explore',
  'plan',
  'reviewer',
  'librarian',
  'oracle',
]);
const FOREIGN_DIRS = [
  '.agents',
  '.cursor',
  '.codex',
  '.gemini',
  '.github/skills',
  '.github/prompts',
  '.github/copilot-instructions.md',
  'GEMINI.md',
];

function lint() {
  const problems = [];
  const add = (file, message) => problems.push(`${rel(file)}: ${message}`);

  for (const skill of skills()) {
    if (!skill.exists) {
      add(skill.dir, 'missing SKILL.md');
      continue;
    }
    if (skill.data.name !== skill.name)
      add(
        skill.file,
        `name "${skill.data.name}" must equal the folder "${skill.name}"`,
      );
    const description = String(skill.data.description ?? '');
    if (description.length < 40)
      add(
        skill.file,
        'description shorter than 40 characters – agents will not know when to load it',
      );
    if (description.length > 1024)
      add(skill.file, 'description longer than 1024 characters');
    if (!skill.managed && !/\b(use|load|when|before)\b/i.test(description))
      add(
        skill.file,
        'description should say when to use the skill (use/load/when/before)',
      );
    if (skill.body.trim().length < 80) add(skill.file, 'body is almost empty');
    for (const [, target] of skill.body.matchAll(
      /\]\((?!https?:|#|mailto:)([^)\s]+)\)/g,
    )) {
      if (!existsSync(join(skill.dir, target)))
        add(skill.file, `broken link ${target}`);
    }
  }

  const names = new Set(agents().map((agent) => agent.name));
  for (const agent of agents()) {
    if (agent.data.name !== agent.name)
      add(agent.file, `name must equal the file name "${agent.name}"`);
    if (String(agent.data.description ?? '').length < 40)
      add(agent.file, 'description shorter than 40 characters');
    for (const spawn of asList(agent.data.spawns)) {
      if (!names.has(spawn) && !BUILTIN_AGENTS.has(spawn))
        add(agent.file, `spawns unknown agent "${spawn}"`);
    }
    for (const tool of asList(agent.data.tools)) {
      if (!OMP_TOOLS.has(tool)) add(agent.file, `unknown tool "${tool}"`);
    }
  }

  for (const command of commands()) {
    if (command.managed) continue;
    if (!command.data.description) add(command.file, 'missing description');
    if (
      /\$(ARGUMENTS|@|1)\b/.test(command.body) &&
      !command.data['argument-hint']
    )
      add(command.file, 'uses arguments but has no argument-hint');
    if (!/^[a-z]+-[a-z0-9-]+$/.test(command.name))
      add(command.file, 'command files are named <namespace>-<name>.md');
    if ('allowed-tools' in command.data)
      add(
        command.file,
        'allowed-tools is a Claude Code field; oh-my-pi ignores it',
      );
    for (const [, ref] of command.body.matchAll(
      /(?:^|\s)\/([a-z]+-[a-z0-9-]+)/g,
    )) {
      if (!existsSync(join(paths.commands, `${ref}.md`)))
        add(command.file, `refers to unknown command /${ref}`);
    }
  }

  for (const rule of rules()) {
    if (!rule.data.description) add(rule.file, 'missing description');
    if (
      !asList(rule.data.condition).length &&
      !asList(rule.data.astCondition).length
    )
      add(rule.file, 'needs condition or astCondition');
    if (!asList(rule.data.scope).length && !asList(rule.data.globs).length)
      add(rule.file, 'needs scope or globs');
    for (const pattern of asList(rule.data.condition)) {
      try {
        new RegExp(pattern);
      } catch (error) {
        add(rule.file, `invalid regex ${pattern}: ${error.message}`);
      }
    }
  }

  for (const hook of hooks()) {
    if (!/export default function/.test(read(hook.file)))
      add(hook.file, 'a hook module must default-export a factory');
  }
  for (const tool of tools()) {
    if (!/export default/.test(tool.source))
      add(tool.file, 'a tool module must default-export a factory');
    if (!/name:\s*'[a-z_]+'/.test(tool.source))
      add(tool.file, 'tool name must be snake_case');
  }

  for (const [name, server] of Object.entries(mcpServers())) {
    if (!server.command && !server.url)
      add(paths.mcp, `server "${name}" has neither command nor url`);
    if (server.command === 'npx') {
      const pkg = asList(server.args).find((arg) => !arg.startsWith('-'));
      if (!pkg || !/@\d+\.\d+\.\d+$/.test(pkg))
        add(
          paths.mcp,
          `server "${name}" must pin an exact npm version (pkg@x.y.z)`,
        );
    }
  }

  for (const foreign of FOREIGN_DIRS) {
    if (existsSync(join(ROOT, foreign)))
      add(
        join(ROOT, foreign),
        'AI configuration lives only in .omp/ – move it there or delete it',
      );
  }

  return problems;
}

function catalogText() {
  const row = (cells) =>
    `| ${cells
      .map((cell) =>
        String(cell ?? '')
          .replaceAll('|', '\\|')
          .replace(/\s+/g, ' ')
          .trim(),
      )
      .join(' | ')} |`;
  const toolName = (source) => /name:\s*'([a-z_]+)'/.exec(source)?.[1] ?? '?';
  const toolDescription = (source) =>
    /description:\s*\n?\s*'([^']+)'/.exec(source)?.[1] ?? '';
  return [
    '# AI catalog',
    '',
    GENERATED('.omp/ and openspec/'),
    '',
    'Everything oh-my-pi loads in this repository. All sources live in `.omp/`; specs in `openspec/`.',
    '',
    `## Skills (${skills().length}) – \`.omp/skills\``,
    '',
    '| Skill | When to load | Owner |',
    '| --- | --- | --- |',
    ...skills().map((s) =>
      row([
        `\`${s.name}\``,
        s.data.description,
        s.managed ? 'openspec' : 'team',
      ]),
    ),
    '',
    `## Agents (${agents().length}) – \`.omp/agents\``,
    '',
    '| Agent | Role | Tools | Spawns | Model |',
    '| --- | --- | --- | --- | --- |',
    ...agents().map((a) =>
      row([
        `\`${a.name}\``,
        a.data.description,
        asList(a.data.tools).join(', ') || 'all',
        asList(a.data.spawns).join(', ') || '–',
        asList(a.data.model).join(', ') || 'default',
      ]),
    ),
    '',
    `## Commands (${commands().length}) – \`.omp/commands\``,
    '',
    '| Command | Arguments | What it does |',
    '| --- | --- | --- |',
    ...commands().map((c) =>
      row([
        `\`/${c.name}\``,
        c.data['argument-hint'] ?? '',
        c.data.description,
      ]),
    ),
    '',
    `## Stream rules (${rules().length}) – \`.omp/rules\` and \`.omp/RULES.md\``,
    '',
    '| Rule | Fires on | Scope |',
    '| --- | --- | --- |',
    ...rules().map((r) =>
      row([
        `\`${r.name}\``,
        r.data.description,
        asList(r.data.scope).join(', '),
      ]),
    ),
    row(['`RULES.md`', 'always-on project rules (sticky)', 'every turn']),
    '',
    `## Hooks (${hooks().length}) – \`.omp/hooks\``,
    '',
    '| Hook | Phase | Policy |',
    '| --- | --- | --- |',
    ...hooks().map((h) =>
      row([
        `\`${h.name}\``,
        h.phase === 'pre' ? 'tool_call' : 'tool_result',
        'see `.omp/hooks/policy.ts`',
      ]),
    ),
    '',
    `## Custom tools (${tools().length}) – \`.omp/tools\``,
    '',
    '| Tool | What it does |',
    '| --- | --- |',
    ...tools().map((t) =>
      row([`\`${toolName(t.source)}\``, toolDescription(t.source)]),
    ),
    '',
    `## MCP servers (${Object.keys(mcpServers()).length}) – \`.omp/mcp.json\``,
    '',
    '| Server | Command |',
    '| --- | --- |',
    ...Object.entries(mcpServers()).map(([name, s]) =>
      row([`\`${name}\``, `\`${[s.command, ...asList(s.args)].join(' ')}\``]),
    ),
    '',
    '## OpenSpec',
    '',
    '| Kind | Name |',
    '| --- | --- |',
    ...list(paths.specs, isDir).map((dir) =>
      row(['spec', `\`${dir.split(/[\\/]/).pop()}\``]),
    ),
    ...list(paths.changes, (p) => isDir(p) && !p.endsWith('archive')).map(
      (dir) => row(['change', `\`${dir.split(/[\\/]/).pop()}\``]),
    ),
    '',
  ].join('\n');
}

function formatted(text, name) {
  const scratch = join(ROOT, '.cache', 'ai', name);
  mkdirSync(dirname(scratch), { recursive: true });
  writeFileSync(scratch, text);
  spawnSync(
    'pnpm',
    [
      'exec',
      'prettier',
      '--ignore-path',
      '.prettierignore',
      '--log-level',
      'warn',
      '--write',
      scratch,
    ],
    { cwd: ROOT },
  );
  return read(scratch);
}

function catalog(check) {
  const next = formatted(catalogText(), 'CATALOG.md');
  const current = existsSync(paths.catalog) ? read(paths.catalog) : '';
  if (current === next) {
    console.log('catalog: up to date');
    return true;
  }
  if (check) {
    console.log('catalog: out of date – run `pnpm ai:catalog`');
    return false;
  }
  mkdirSync(dirname(paths.catalog), { recursive: true });
  writeFileSync(paths.catalog, next);
  console.log(`catalog: updated ${rel(paths.catalog)}`);
  return true;
}

function ttsrSelfTest() {
  const omp = spawnSync('omp', ['ttsr', 'list'], {
    cwd: ROOT,
    encoding: 'utf8',
  });
  if (omp.error) {
    console.log('omp: not installed here – stream rules not verified');
    return true;
  }
  const missing = rules().filter((r) => !omp.stdout.includes(r.name));
  for (const r of missing) console.log(`✖ omp does not load rule ${r.name}`);
  console.log(
    missing.length
      ? 'omp rules: incomplete'
      : `omp rules: all ${rules().length} loaded`,
  );
  return !missing.length;
}

function pack() {
  const out = join(ROOT, 'dist', 'ai');
  const stage = join(out, 'omp-config');
  rmSync(out, { recursive: true, force: true });
  mkdirSync(stage, { recursive: true });
  cpSync(join(ROOT, '.omp'), join(stage, '.omp'), { recursive: true });
  cpSync(paths.catalog, join(stage, 'CATALOG.md'));
  const archive = join(out, 'omp-config.tar.gz');
  execFileSync('tar', ['-czf', archive, '-C', out, 'omp-config']);
  console.log(
    `packed ${skills().length} skills, ${agents().length} agents, ${commands().length} commands, ${rules().length} rules, ${hooks().length} hooks, ${tools().length} tools → ${rel(archive)}`,
  );
  console.log(
    'install for every project:  tar -xzf dist/ai/omp-config.tar.gz -C /tmp && cp -r /tmp/omp-config/.omp/{skills,agents,commands,rules} ~/.omp/agent/',
  );
}

function claude(check) {
  const stale = syncClaude(check, (text, name) =>
    formatted(text, name.replaceAll('/', '__')),
  );
  if (!stale.length) {
    console.log('claude code layer: up to date');
    return true;
  }
  console.log(
    `claude code layer: ${check ? 'out of date – run `pnpm ai:claude`' : 'updated'}`,
  );
  for (const file of stale) console.log(`  ${file}`);
  return !check;
}

const [command = 'help', ...flags] = process.argv.slice(2);
const summary = () =>
  `${skills().length} skills, ${agents().length} agents, ${commands().length} commands, ${rules().length} rules, ${hooks().length} hooks, ${tools().length} tools, ${Object.keys(mcpServers()).length} MCP servers`;

switch (command) {
  case 'lint': {
    const problems = lint();
    for (const problem of problems) console.log(`✖ ${problem}`);
    console.log(
      problems.length ? `${problems.length} problem(s)` : `✔ ${summary()}`,
    );
    process.exit(problems.length ? 1 : 0);
  }
  case 'catalog':
    process.exit(catalog(flags.includes('--check')) ? 0 : 1);
  case 'claude':
    process.exit(claude(flags.includes('--check')) ? 0 : 1);
  case 'pack':
    pack();
    break;
  case 'check': {
    const problems = lint();
    for (const problem of problems) console.log(`✖ ${problem}`);
    console.log(
      problems.length
        ? `lint: ${problems.length} problem(s)`
        : `lint: ${summary()}`,
    );
    const catalogued = catalog(true);
    const claudeOk = claude(true);
    const spec = spawnSync(
      'pnpm',
      ['exec', 'openspec', 'validate', '--all', '--strict', '--no-interactive'],
      { cwd: ROOT, encoding: 'utf8' },
    );
    console.log(
      spec.status === 0
        ? 'openspec: valid'
        : `openspec: invalid\n${spec.stdout}${spec.stderr}`,
    );
    const ttsr = flags.includes('--no-omp') ? true : ttsrSelfTest();
    const ok =
      !problems.length && catalogued && claudeOk && spec.status === 0 && ttsr;
    console.log(
      ok
        ? '✔ oh-my-pi setup is consistent'
        : '✖ run `pnpm ai:fix`, then fix what remains',
    );
    process.exit(ok ? 0 : 1);
  }
  default:
    console.log(`usage: node scripts/ai/ai.mjs <lint|catalog|claude|pack|check> [--check] [--no-omp]

  lint      validate .omp skills, agents, commands, rules, hooks, tools and mcp.json
  catalog   regenerate docs/ai/CATALOG.md (--check: fail if stale)
  claude    regenerate the Claude Code layer (CLAUDE.md, .claude/, .mcp.json) from .omp (--check: fail if stale)
  pack      bundle .omp into dist/ai/omp-config.tar.gz
  check     lint + catalog --check + claude --check + openspec validate + omp ttsr list (--no-omp in CI)`);
}
