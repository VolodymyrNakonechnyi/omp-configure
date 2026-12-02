#!/usr/bin/env node
import { spawnSync } from 'node:child_process';
import {
  existsSync,
  mkdirSync,
  readdirSync,
  readFileSync,
  rmSync,
  statSync,
  symlinkSync,
  writeFileSync,
} from 'node:fs';
import { dirname, join, relative } from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
const args = process.argv.slice(2);
const flag = (name, fallback) => {
  const i = args.indexOf(`--${name}`);
  return i >= 0 ? args[i + 1] : fallback;
};
const change = args.find(
  (a, i) => !a.startsWith('--') && !args[i - 1]?.startsWith('--'),
);
const base = flag('base', 'main');
const settings = existsSync(join(ROOT, '.omp', 'review.json'))
  ? JSON.parse(readFileSync(join(ROOT, '.omp', 'review.json'), 'utf8'))
  : {};
const TEST_DIR = settings.testDir ?? '.';
const SCAN_DIRS = settings.scan ?? ['src'];
const skipTests = args.includes('--skip-tests');

if (!change) {
  console.error(
    'usage: pnpm review <openspec-change> [--base <branch>] [--skip-tests]',
  );
  process.exit(2);
}
const changeDir = join(ROOT, 'openspec', 'changes', change);
if (!existsSync(changeDir)) {
  console.error(`no OpenSpec change ${change} in openspec/changes`);
  process.exit(2);
}
const OUT = join(ROOT, 'docs', 'quality', 'reviews', change);
mkdirSync(OUT, { recursive: true });

const log = (msg) => process.stderr.write(`[review] ${msg}\n`);
function run(cmd, cmdArgs, opts = {}) {
  const r = spawnSync(cmd, cmdArgs, {
    cwd: ROOT,
    encoding: 'utf8',
    maxBuffer: 64 * 1024 * 1024,
    ...opts,
  });
  return {
    code: r.status ?? 1,
    out: `${r.stdout ?? ''}${r.stderr ?? ''}`,
    stdout: r.stdout ?? '',
    error: r.error,
  };
}
const tail = (text, n = 15) => text.trim().split('\n').slice(-n).join('\n');
const walk = (dir) =>
  readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    return statSync(path).isDirectory() ? walk(path) : [path];
  });

log(`change ${change}, base ${base}`);
const mergeBase = run('git', ['merge-base', base, 'HEAD']).stdout.trim();
const head = run('git', ['rev-parse', '--short', 'HEAD']).stdout.trim();
const branch = run('git', ['branch', '--show-current']).stdout.trim();
const changed = [
  ...new Set([
    ...run('git', ['diff', '--name-only', mergeBase]).stdout.split('\n'),
    ...run('git', ['ls-files', '--others', '--exclude-standard']).stdout.split(
      '\n',
    ),
  ]),
]
  .filter(Boolean)
  .sort();
const commits = run('git', ['log', '--format=%h %s', `${mergeBase}..HEAD`])
  .stdout.trim()
  .split('\n')
  .filter(Boolean);

log('openspec');
const proposal = readFileSync(join(changeDir, 'proposal.md'), 'utf8');
const why = (/## Why\s+([\s\S]*?)(\n## |$)/.exec(proposal)?.[1] ?? '').trim();
const tasksText = existsSync(join(changeDir, 'tasks.md'))
  ? readFileSync(join(changeDir, 'tasks.md'), 'utf8')
  : '';
const tasks = [...tasksText.matchAll(/^- \[( |x)\] (.+)$/gm)].map((m) => ({
  done: m[1] === 'x',
  text: m[2],
}));
const scenarios = [];
const specsDir = join(changeDir, 'specs');
for (const file of existsSync(specsDir)
  ? walk(specsDir).filter((f) => f.endsWith('spec.md'))
  : []) {
  const capability = relative(specsDir, dirname(file));
  let requirement = '';
  for (const line of readFileSync(file, 'utf8').split('\n')) {
    const req = /^### Requirement: (.+)$/.exec(line);
    if (req) requirement = req[1].trim();
    const sc = /^#### Scenario: (.+)$/.exec(line);
    if (sc)
      scenarios.push({
        capability,
        requirement,
        title: sc[1].trim(),
        tests: [],
      });
  }
}
const validate = run('pnpm', [
  'exec',
  'openspec',
  'validate',
  change,
  '--strict',
  '--no-interactive',
]);

log('static checks');
const typecheck = run('pnpm', ['typecheck']);
const lint = run('pnpm', ['lint']);

let tests = {
  ran: false,
  total: 0,
  passed: 0,
  failed: 0,
  suites: [],
  failures: [],
};
if (!skipTests) {
  log('tests');
  const jsonPath = join(OUT, '.jest.json');
  run(
    'node',
    [
      '--env-file-if-exists=.env',
      '--experimental-vm-modules',
      'node_modules/jest/bin/jest.js',
      '--json',
      `--outputFile=${jsonPath}`,
    ],
    { cwd: join(ROOT, TEST_DIR) },
  );
  if (existsSync(jsonPath)) {
    const jest = JSON.parse(readFileSync(jsonPath, 'utf8'));
    const assertions = jest.testResults.flatMap((suite) =>
      suite.assertionResults.map((a) => ({
        suite: relative(ROOT, suite.name),
        title: a.title,
        fullName: a.fullName,
        status: a.status,
      })),
    );
    const touches = (suite) => {
      const source = suite
        .replace(/\.(spec|test)\.ts$/, '.ts')
        .replace(/\.guards\.ts$/, '.ts');
      return changed.includes(suite) || changed.includes(source);
    };
    tests = {
      ran: true,
      total: jest.numTotalTests,
      passed: jest.numPassedTests,
      failed: jest.numFailedTests,
      suites: jest.testResults.map((s) => ({
        suite: relative(ROOT, s.name),
        status: s.status,
        touched: touches(relative(ROOT, s.name)),
        message:
          s.status === 'failed'
            ? tail(s.message.replace(/\u001b\[[0-9;]*m/g, ''), 4)
            : '',
      })),
      failures: assertions.filter((a) => a.status === 'failed'),
    };
    for (const scenario of scenarios) {
      const key = scenario.title.toLowerCase();
      scenario.tests = assertions
        .filter(
          (a) =>
            a.title.toLowerCase().includes(key) ||
            a.fullName.toLowerCase().includes(key),
        )
        .map((a) => ({ name: a.fullName, suite: a.suite, status: a.status }));
    }
  }
}

function failingOnBase(suites) {
  if (!suites.length) return new Map();
  log(`re-running ${suites.length} failing suite(s) on the base commit`);
  const dir = join(ROOT, '.cache', 'review-base');
  run('git', ['worktree', 'remove', '--force', dir]);
  rmSync(dir, { recursive: true, force: true });
  if (run('git', ['worktree', 'add', '--detach', dir, mergeBase]).code !== 0)
    return new Map();
  const result = new Map();
  try {
    for (const nm of ['node_modules', join(TEST_DIR, 'node_modules')]) {
      if (existsSync(join(ROOT, nm)) && !existsSync(join(dir, nm)))
        symlinkSync(join(ROOT, nm), join(dir, nm));
    }
    const envFile = join(TEST_DIR, '.env');
    if (existsSync(join(ROOT, envFile)) && !existsSync(join(dir, envFile)))
      symlinkSync(join(ROOT, envFile), join(dir, envFile));
    for (const suite of suites) {
      const rel = relative(TEST_DIR, suite);
      if (!existsSync(join(dir, suite))) {
        result.set(suite, 'absent');
        continue;
      }
      const r = run(
        'node',
        [
          '--env-file-if-exists=.env',
          '--experimental-vm-modules',
          'node_modules/jest/bin/jest.js',
          rel,
        ],
        { cwd: join(dir, TEST_DIR) },
      );
      result.set(suite, r.code === 0 ? 'passed' : 'failed');
    }
  } finally {
    run('git', ['worktree', 'remove', '--force', dir]);
  }
  return result;
}

const touchedFailing = tests.suites.filter(
  (x) => x.status === 'failed' && x.touched,
);
const baseStatus = failingOnBase(touchedFailing.map((x) => x.suite));
for (const suite of touchedFailing)
  suite.onBase = baseStatus.get(suite.suite) ?? 'unknown';

log('codeqa compare');
const compareDir = join(OUT, 'codeqa');
const compareRun = run('bash', [
  'scripts/quality/compare.sh',
  base,
  compareDir,
]);
const cmp = existsSync(join(compareDir, 'compare.json'))
  ? JSON.parse(readFileSync(join(compareDir, 'compare.json'), 'utf8'))
  : null;

log('stream rules');
let rules = { ran: false, hits: [] };
const scan = run('omp', ['ttsr', 'scan', ...SCAN_DIRS, '--json']);
if (!scan.error && scan.stdout.trim().startsWith('{')) {
  const data = JSON.parse(scan.stdout);
  rules = {
    ran: true,
    hits: data.files
      .filter((f) => changed.includes(f.filePath))
      .flatMap((f) =>
        f.matches
          .filter((m) => m.path.includes('.omp/rules/'))
          .map((m) => ({ file: f.filePath, rule: m.name })),
      ),
  };
}

log('AST diff (astqa)');
const astDir = join(OUT, 'ast');
mkdirSync(astDir, { recursive: true });
const astRun = run('node', [
  'tools/astqa/src/cli.ts',
  'diff',
  '--base',
  mergeBase,
  '--out',
  relative(ROOT, join(astDir, 'diff.json')),
  '--json',
]);
const ast =
  astRun.code === 0 && existsSync(join(astDir, 'diff.json'))
    ? JSON.parse(readFileSync(join(astDir, 'diff.json'), 'utf8'))
    : null;
const astOwner = (rule) =>
  rule.startsWith('security/') || rule.startsWith('api/')
    ? 'security-auditor'
    : rule.startsWith('test/')
      ? 'test-engineer'
      : 'code-reviewer';

const blockers = [];
const actions = [];
if (typecheck.code !== 0) blockers.push('pnpm typecheck fails');
if (lint.code !== 0) blockers.push('pnpm lint fails');
if (validate.code !== 0)
  blockers.push(`openspec validate ${change} --strict fails`);
for (const s of touchedFailing) {
  if (s.onBase === 'failed') {
    actions.push({
      owner: 'test-engineer',
      what: `fix pre-existing failing suite ${s.suite}`,
      evidence:
        'fails on the base commit too – not a regression of this change',
    });
  } else {
    blockers.push(
      `${s.onBase === 'absent' ? 'new' : 'regressed'} failing test suite: ${s.suite} (on base: ${s.onBase})`,
    );
  }
}
if (cmp) {
  if (cmp.base.grade < cmp.head.grade)
    blockers.push(`codeqa grade dropped ${cmp.base.grade} → ${cmp.head.grade}`);
  for (const s of cmp.summary.new_security_high ?? [])
    blockers.push(`new high-severity security finding: ${s}`);
} else {
  actions.push({
    owner: 'human',
    what: 'codeqa compare did not run – set CODEQA_HOME',
    evidence: tail(compareRun.out, 3),
  });
}
if (ast) {
  for (const f of ast.newFindings.filter((x) => x.severity === 'high'))
    blockers.push(
      `new high AST finding ${f.rule} at ${f.file}:${f.line} – ${f.message}`,
    );
  for (const a of ast.attention)
    actions.push({
      owner: 'security-auditor',
      what: `${a.route}: ${a.message}`,
      evidence: `astqa diff, ${a.file}:${a.line}`,
    });
  for (const f of ast.newFindings.filter((x) => x.severity !== 'high'))
    actions.push({
      owner: astOwner(f.rule),
      what: `${f.file}:${f.line}: ${f.rule} – ${f.message}`,
      evidence: 'new AST finding against the base',
    });
} else {
  actions.push({
    owner: 'human',
    what: 'astqa diff did not run',
    evidence: tail(astRun.out, 3),
  });
}
for (const s of scenarios.filter((x) => tests.ran && !x.tests.length)) {
  actions.push({
    owner: 'test-engineer',
    what: `cover scenario "${s.title}" (${s.capability})`,
    evidence: 'no test name quotes the scenario',
  });
}
for (const s of scenarios.filter((x) =>
  x.tests.some((t) => t.status === 'failed'),
)) {
  blockers.push(`scenario "${s.title}" has a failing test`);
}
for (const t of tasks.filter((x) => !x.done))
  actions.push({
    owner: 'human',
    what: `open task: ${t.text}`,
    evidence: 'tasks.md',
  });
for (const f of cmp?.files ?? []) {
  const after = f.after;
  if (
    after &&
    ['high', 'critical'].includes(after.risk_level) &&
    !after.metrics.has_test
  ) {
    actions.push({
      owner: 'test-engineer',
      what: `add tests for ${f.path}`,
      evidence: `risk ${after.risk} (${after.risk_level}), no test references it`,
    });
  }
  for (const n of f.new_findings.filter((x) => x.rule !== 'no-tests')) {
    actions.push({
      owner: n.agent === 'security' ? 'security-auditor' : 'code-reviewer',
      what: `${f.path}: ${n.rule} – ${n.message}`,
      evidence: 'new codeqa finding against the base',
    });
  }
}
for (const h of rules.hits)
  actions.push({
    owner: 'code-reviewer',
    what: `${h.file}: stream rule ${h.rule}`,
    evidence: 'omp ttsr scan',
  });
if (cmp && cmp.quality_delta < -1)
  actions.push({
    owner: 'quality-lead',
    what: `quality index fell by ${-cmp.quality_delta}`,
    evidence: 'codeqa compare',
  });

const verdict = blockers.length
  ? 'block'
  : actions.length
    ? 'pass-with-actions'
    : 'pass';
const covered = scenarios.filter(
  (s) => s.tests.length && s.tests.every((t) => t.status === 'passed'),
).length;
const evidence = {
  change,
  branch,
  head,
  base: { ref: base, sha: mergeBase },
  generatedAt: new Date().toISOString(),
  verdict,
  blockers,
  actions,
  commits,
  changed,
  openspec: { valid: validate.code === 0, tasks, scenarios },
  checks: { typecheck: typecheck.code === 0, lint: lint.code === 0 },
  tests,
  codeqa: cmp,
  ast,
  rules,
};
writeFileSync(
  join(OUT, 'evidence.json'),
  `${JSON.stringify(evidence, null, 2)}\n`,
);

const mark = (ok) => (ok ? '✔' : '✖');
const cell = (text) =>
  String(text ?? '')
    .replaceAll('|', '\\|')
    .replace(/\s+/g, ' ');
const reportPath = join(OUT, 'REVIEW.md');
const previous = existsSync(reportPath) ? readFileSync(reportPath, 'utf8') : '';
const agentsBlock =
  /<!-- agents:start -->[\s\S]*<!-- agents:end -->/.exec(previous)?.[0] ??
  '<!-- agents:start -->\n_Not reviewed by the agent team yet. Run `/quality-change ' +
    change +
    ' <base>` in oh-my-pi or Claude Code._\n<!-- agents:end -->';

const md = [
  `# Quality review: ${change}`,
  '',
  `Branch \`${branch}\` at \`${head}\` against \`${base}\` (merge-base \`${mergeBase.slice(0, 8)}\`), generated by \`pnpm review\`.`,
  '',
  `## Verdict: **${verdict}**`,
  '',
  ...(blockers.length
    ? ['Blockers:', '', ...blockers.map((b) => `- ${b}`), '']
    : []),
  `| Check | Result |`,
  `| --- | --- |`,
  `| OpenSpec \`validate --strict\` | ${mark(validate.code === 0)} |`,
  `| Tasks | ${tasks.filter((t) => t.done).length}/${tasks.length} done |`,
  `| Scenarios covered by passing tests | ${tests.ran ? `${covered}/${scenarios.length}` : 'tests skipped'} |`,
  `| \`pnpm typecheck\` | ${mark(typecheck.code === 0)} |`,
  `| \`pnpm lint\` | ${mark(lint.code === 0)} |`,
  `| API tests | ${tests.ran ? `${tests.passed}/${tests.total} passed; regressions: ${touchedFailing.filter((s) => s.onBase !== 'failed').length}, pre-existing failures in touched suites: ${touchedFailing.filter((s) => s.onBase === 'failed').length}` : 'skipped'} |`,
  `| codeqa | ${cmp ? `${cmp.base.grade} ${cmp.base.quality_index.toFixed(1)} → ${cmp.head.grade} ${cmp.head.quality_index.toFixed(1)} (${cmp.quality_delta >= 0 ? '+' : ''}${cmp.quality_delta})` : 'not run'} |`,
  `| Stream rules on changed files | ${rules.ran ? `${rules.hits.length} hit(s)` : 'omp not available'} |`,
  `| AST (astqa diff) | ${ast ? `${ast.routes.length} route change(s), ${ast.attention.length} attention, ${ast.newFindings.length} new / ${ast.fixedFindings.length} fixed finding(s)` : 'not run'} |`,
  '',
  '## Why this change',
  '',
  why,
  '',
  '## Spec coverage',
  '',
  '| Capability | Scenario | Tests |',
  '| --- | --- | --- |',
  ...scenarios.map(
    (s) =>
      `| ${s.capability} | ${cell(s.title)} | ${s.tests.length ? s.tests.map((t) => `${t.status === 'passed' ? '✔' : '✖'} ${cell(t.name)}`).join('<br>') : '✖ none'} |`,
  ),
  '',
  '## Tasks',
  '',
  ...tasks.map((t) => `- [${t.done ? 'x' : ' '}] ${t.text}`),
  '',
  '## Code quality delta (codeqa)',
  '',
  ...(cmp
    ? [
        '| File | Status | Risk base → now | Level | Tested | New findings |',
        '| --- | --- | --- | --- | --- | --- |',
        ...cmp.files.map((f) => {
          const b = f.before;
          const a = f.after;
          return `| \`${f.path}\` | ${f.status} | ${b ? b.risk.toFixed(2) : '–'} → ${a ? a.risk.toFixed(2) : '–'} | ${b?.risk_level ?? '–'} → ${a?.risk_level ?? 'removed'} | ${a?.metrics.has_test ? 'yes' : 'no'} | ${f.new_findings.map((n) => `${n.rule}`).join(', ') || '–'} |`;
        }),
        '',
        `Not analysed by codeqa (docs, specs, config): ${cmp.changed.not_analysed.length} file(s). Full table: \`codeqa/compare.md\`.`,
      ]
    : ['codeqa compare did not run.']),
  '',
  '## API surface and AST findings (astqa)',
  '',
  ...(ast
    ? [
        ...(ast.routes.length
          ? [
              '| Route | Change |',
              '| --- | --- |',
              ...ast.routes.map(
                (r) =>
                  `| \`${r.key}\` | ${r.change}${r.fields.length ? ': ' + cell(r.fields.join('; ')) : ''} |`,
              ),
              '',
            ]
          : ['No route changed.', '']),
        ...(ast.attention.length
          ? [
              'Attention – access changed on routes that keep an open finding:',
              '',
              ...ast.attention.map(
                (a) => `- \`${a.file}:${a.line}\` ${cell(a.message)}`,
              ),
              '',
            ]
          : []),
        `New findings: ${ast.newFindings.map((f) => `\`${f.rule}\` ${f.file}:${f.line}`).join(', ') || 'none'}. Fixed: ${ast.fixedFindings.length}. Full diff: \`ast/diff.json\`.`,
      ]
    : ['astqa diff did not run.']),
  '',
  '## Tests',
  '',
  ...(tests.ran
    ? [
        `${tests.passed} of ${tests.total} API tests pass.`,
        '',
        '| Suite | Status | Touched by the change | On base |',
        '| --- | --- | --- | --- |',
        ...tests.suites.map(
          (s) =>
            `| \`${s.suite}\` | ${s.status} | ${s.touched ? 'yes' : 'no'} | ${s.onBase ?? '–'} |`,
        ),
      ]
    : ['Skipped (--skip-tests).']),
  '',
  '## Actions',
  '',
  ...(actions.length
    ? [
        '| # | Owner | Action | Evidence |',
        '| --- | --- | --- | --- |',
        ...actions.map(
          (a, i) =>
            `| ${i + 1} | ${a.owner} | ${cell(a.what)} | ${cell(a.evidence)} |`,
        ),
      ]
    : ['None.']),
  '',
  '## Commits',
  '',
  ...commits.map((c) => `- ${c}`),
  '',
  '## Agent review',
  '',
  agentsBlock,
  '',
];
writeFileSync(reportPath, md.join('\n'));
spawnSync(
  'pnpm',
  [
    'exec',
    'prettier',
    '--log-level',
    'warn',
    '--write',
    reportPath,
    join(OUT, 'evidence.json'),
  ],
  { cwd: ROOT },
);

console.log(
  `${verdict.toUpperCase()} – ${change}: ${blockers.length} blocker(s), ${actions.length} action(s), scenarios ${covered}/${scenarios.length}`,
);
console.log(`report: ${relative(ROOT, reportPath)}`);
process.exit(verdict === 'block' ? 1 : 0);
