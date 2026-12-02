import { readFileSync, readdirSync, writeFileSync, mkdirSync } from 'node:fs';
import { createRequire } from 'node:module';
import { join } from 'node:path';
import { analyzeSource } from '../src/engine.ts';
import { gitRoot } from '../src/project.ts';
import { parseSource } from '../src/tree.ts';

const root = gitRoot(process.cwd());
const require = createRequire(join(root, 'package.json'));
const YAML = require('yaml') as {
  parse: (text: string) => { condition?: string[]; scope?: string[] };
};

interface StreamRule {
  name: string;
  conditions: RegExp[];
  scopes: RegExp[];
}

const glob = (g: string) => {
  const body = g
    .split('**/')
    .map((part) =>
      part
        .split('*')
        .map((x) => x.replace(/[.+^${}()|[\]\\]/g, '\\$&'))
        .join('[^/]*'),
    )
    .join('(?:.*/)?');
  return new RegExp(`^${body}$`);
};

const streamRules: StreamRule[] = readdirSync(join(root, '.omp/rules'))
  .filter((f) => f.endsWith('.md'))
  .map((f) => {
    const front = readFileSync(join(root, '.omp/rules', f), 'utf8').split(
      '---',
    )[1];
    const data = YAML.parse(front);
    return {
      name: f.replace(/\.md$/, ''),
      conditions: (data.condition ?? []).map((c) => new RegExp(c, 'g')),
      scopes: (data.scope ?? []).map((s) => glob(/\((.*)\)/.exec(s)?.[1] ?? s)),
    };
  });

const STREAM: Record<string, string> = {
  'domain/money-as-number': 'money-as-decimal',
  'domain/status-write-outside-state': 'status-through-state',
  'api/mutation-skips-throttle': 'no-skip-throttle',
  'api/hand-validation-in-controller': 'no-hand-validation-in-controllers',
  'react/fetch-in-component': 'no-fetch-in-components',
  'react/inline-query-key': 'no-inline-query-keys',
};

function regexHits(
  rule: string | undefined,
  path: string,
  code: string,
): number {
  const r = streamRules.find((x) => x.name === rule);
  if (!r || !r.scopes.some((s) => s.test(path))) return 0;
  return r.conditions.reduce((n, c) => n + (code.match(c)?.length ?? 0), 0);
}

function astHits(rule: string, path: string, code: string): number {
  return analyzeSource(parseSource(path, code)).findings.filter(
    (f) => f.rule === rule,
  ).length;
}

interface Mutant {
  id: string;
  defect: boolean;
  rule: string;
  file: string;
  find: string;
  insert: string;
  replace?: string;
  what: string;
}

const SVC = 'apps/api/src/lots/lots.service.ts';
const HAS_BIDS = '  async hasBids(id: LotId): Promise<boolean> {';
const CAT = 'apps/api/src/categories/categories.controller.ts';
const CAT_POST = '  @Post()\n  @Authenticate()\n  @UseGuards(AdminGuard)';
const LOTS_CTL = 'apps/api/src/lots/lots.controller.ts';
const CTL_END = "  @Post(':id/submit')";
const ADMIN = 'apps/admin/src/AdminApp.tsx';
const LOTPAGE = 'apps/client/src/LotPage.tsx';
const BID_STATE = "  const [amount, setAmount] = useState('');";

const mutants: Mutant[] = [
  {
    id: 'D1',
    defect: true,
    rule: 'domain/money-as-number',
    file: SVC,
    find: HAS_BIDS,
    what: 'parseFloat() of two prices',
    insert:
      '  isCheaper(a: { price: string }, b: { price: string }): boolean {\n    return parseFloat(a.price) < parseFloat(b.price);\n  }\n\n',
  },
  {
    id: 'D2',
    defect: true,
    rule: 'domain/money-as-number',
    file: SVC,
    find: HAS_BIDS,
    what: 'unary plus on currentPrice',
    insert:
      '  hasPrice(lot: { currentPrice: string }): boolean {\n    return +lot.currentPrice > 0;\n  }\n\n',
  },
  {
    id: 'D3',
    defect: true,
    rule: 'domain/status-write-outside-state',
    file: SVC,
    find: HAS_BIDS,
    what: 'update(lots).set({ status }) in a new method',
    insert:
      '  async forcePublish(id: LotId): Promise<void> {\n    await this.db.update(lots).set({ status: LOT_STATUS.PUBLISHED }).where(eq(lots.id, id));\n  }\n\n',
  },
  {
    id: 'D4',
    defect: true,
    rule: 'domain/status-write-outside-state',
    file: SVC,
    find: HAS_BIDS,
    what: 'status set via a variable object',
    insert:
      '  async forceBlock(id: LotId): Promise<void> {\n    const patch = { status: LOT_STATUS.BLOCKED };\n    await this.db.update(lots).set(patch).where(eq(lots.id, id));\n  }\n\n',
  },
  {
    id: 'D5',
    defect: true,
    rule: 'api/mutation-skips-throttle',
    file: CAT,
    find: CAT_POST,
    what: '@SkipThrottle() on POST /categories',
    insert: '  @SkipThrottle()\n',
  },
  {
    id: 'D6',
    defect: true,
    rule: 'api/mutation-skips-throttle',
    file: CAT,
    find: CAT_POST,
    what: '@SkipThrottle({ default: true }) on POST /categories',
    insert: '  @SkipThrottle({ default: true })\n',
  },
  {
    id: 'D7',
    defect: true,
    rule: 'api/guarded-route-is-public',
    file: CAT,
    find: CAT_POST,
    what: '@Authenticate() replaced by @Public() on an AdminGuard route',
    insert: '',
    replace: '  @Post()\n  @Public()\n  @UseGuards(AdminGuard)',
  },
  {
    id: 'D8',
    defect: true,
    rule: 'security/sql-raw-interpolation',
    file: 'apps/api/src/lots/lots.queries.ts',
    find: "import { lots } from 'src/db/schema';",
    what: 'sql.raw() with a title from the request',
    insert:
      "export const byTitle = (title: string) => sql.raw(`title = '${title}'`);\n",
  },
  {
    id: 'D9',
    defect: true,
    rule: 'security/single-role-check',
    file: 'apps/api/src/common/guards/moderator.guard.ts',
    find: '    if (!canModerate(user.role)) {',
    what: 'guard narrowed to one role',
    insert:
      '    if (user.role !== ROLE.MODERATOR) {\n      throw new ForbiddenException();\n    }\n',
  },
  {
    id: 'D10',
    defect: true,
    rule: 'domain/moderation-without-actor',
    file: SVC,
    find: HAS_BIDS,
    what: 'new moderation action without a user',
    insert:
      '  async rejectStale(id: LotId): Promise<void> {\n    const lot = await LotContext.load(id, this);\n    await lot.reject();\n  }\n\n',
  },
  {
    id: 'D11',
    defect: true,
    rule: 'api/actor-not-forwarded',
    file: LOTS_CTL,
    find: CTL_END,
    what: 'new guarded action route without @CurrentUser()',
    insert:
      "  @Post(':id/feature')\n  @UseGuards(ModeratorGuard)\n  async featureLot(@Param({ schema: lotIdParamSchema }) { id }: LotIdParamDto) {\n    return await this.lotsService.featureLot(id);\n  }\n\n",
  },
  {
    id: 'D12',
    defect: true,
    rule: 'test/placeholder-spec',
    file: 'apps/api/src/common/guards/moderator.guard.spec.ts',
    find: "describe('ModeratorGuard', () => {",
    what: 'placeholder test',
    insert:
      "it('should be defined', () => {\n  expect(new ModeratorGuard()).toBeDefined();\n});\n\n",
  },
  {
    id: 'D13',
    defect: true,
    rule: 'react/fetch-in-component',
    file: ADMIN,
    find: '  const me = useMe();',
    what: 'fetch() in the admin component',
    insert: "  void fetch('/api/lots');\n",
  },
  {
    id: 'D14',
    defect: true,
    rule: 'react/fetch-in-component',
    file: 'apps/client/src/format.ts',
    find: '',
    what: 'fetch() in a .ts helper of the client',
    insert: "export const loadRates = () => fetch('/api/rates');\n",
  },
  {
    id: 'D15',
    defect: true,
    rule: 'react/inline-query-key',
    file: LOTPAGE,
    find: BID_STATE,
    what: 'inline queryKey in a .tsx component',
    insert:
      "  void useQuery({ queryKey: ['lots', lot.id], queryFn: () => null });\n",
  },
  {
    id: 'D16',
    defect: true,
    rule: 'react/inline-query-key',
    file: 'apps/admin/src/queries.ts',
    find: "import { request } from './api';",
    what: 'inline queryKey in queries.ts',
    insert:
      "export const dropLots = (client: QueryClient) => client.removeQueries({ queryKey: ['admin', 'lots'] });\n",
  },
  {
    id: 'D17',
    defect: true,
    rule: 'api/hand-validation-in-controller',
    file: CAT,
    find: '    return await this.categoriesService.createCategory(body);',
    what: 'request body checked by hand',
    insert:
      "    if (!body.name) {\n      throw new BadRequestException('name is required');\n    }\n",
  },
  {
    id: 'S1',
    defect: false,
    rule: 'domain/status-write-outside-state',
    file: SVC,
    find: HAS_BIDS,
    what: 'comment that mentions .set({ status })',
    insert:
      '  // never call .set({ status: next }) directly, use changeStatus()\n',
  },
  {
    id: 'S2',
    defect: false,
    rule: 'domain/status-write-outside-state',
    file: SVC,
    find: HAS_BIDS,
    what: 'status of another table',
    insert:
      "  async voidBid(id: string): Promise<void> {\n    await this.db.update(bids).set({ status: 'void' }).where(eq(bids.id, id));\n  }\n\n",
  },
  {
    id: 'S3',
    defect: false,
    rule: 'domain/money-as-number',
    file: SVC,
    find: HAS_BIDS,
    what: 'error message that quotes Number(amount)',
    insert:
      "  assertPositive(ok: boolean): void {\n    if (!ok) throw new ConflictException('Number(amount) must be positive');\n  }\n\n",
  },
  {
    id: 'S4',
    defect: false,
    rule: 'domain/money-as-number',
    file: SVC,
    find: HAS_BIDS,
    what: 'Number() of a page count next to a price',
    insert:
      '  pages(query: { page?: string; price?: string }): number {\n    return Number(query.page ?? 1);\n  }\n\n',
  },
  {
    id: 'S5',
    defect: false,
    rule: 'api/mutation-skips-throttle',
    file: CAT,
    find: '  async getAllCategories',
    what: '@SkipThrottle() on a GET route',
    insert: '  @SkipThrottle()\n',
  },
  {
    id: 'S6',
    defect: false,
    rule: 'api/mutation-skips-throttle',
    file: CAT,
    find: CAT_POST,
    what: 'comment that mentions @SkipThrottle()',
    insert: '  // do not add @SkipThrottle() here\n',
  },
  {
    id: 'S7',
    defect: false,
    rule: 'api/hand-validation-in-controller',
    file: CAT,
    find: '    return await this.categoriesService.createCategory(body);',
    what: 'BadRequestException after a service result',
    insert:
      "    const taken = await this.categoriesService.isTaken(body);\n    if (taken) {\n      throw new BadRequestException('Category exists');\n    }\n",
  },
  {
    id: 'S8',
    defect: false,
    rule: 'react/fetch-in-component',
    file: ADMIN,
    find: '  const me = useMe();',
    what: 'method called fetch on another object',
    insert: "  const cached = cache.fetch('me');\n",
  },
  {
    id: 'S9',
    defect: false,
    rule: 'react/inline-query-key',
    file: LOTPAGE,
    find: BID_STATE,
    what: 'key built from the factory with a spread',
    insert:
      '  void useQuery({ queryKey: [...lotKeys.all, lot.id], queryFn: () => null });\n',
  },
  {
    id: 'S10',
    defect: false,
    rule: 'security/sql-raw-interpolation',
    file: 'apps/api/src/lots/lots.queries.ts',
    find: "import { lots } from 'src/db/schema';",
    what: 'sql.raw() with a constant',
    insert: "export const now = () => sql.raw('NOW()');\n",
  },
];

const rows = mutants.map((m) => {
  const original = readFileSync(join(root, m.file), 'utf8');
  if (m.find && !original.includes(m.find))
    throw new Error(`${m.id}: anchor not found in ${m.file}`);
  const mutated =
    m.replace !== undefined
      ? original.replace(m.find, m.replace)
      : m.find
        ? original.replace(m.find, m.insert + m.find)
        : original + '\n' + m.insert;
  const ast =
    astHits(m.rule, m.file, mutated) > astHits(m.rule, m.file, original);
  const stream = STREAM[m.rule];
  const regex = stream
    ? regexHits(stream, m.file, mutated) > regexHits(stream, m.file, original)
    : null;
  return { ...m, ast, regex, stream: stream ?? null };
});

const score = (key: 'ast' | 'regex', subset = rows) => {
  const rel = subset.filter((r) => r[key] !== null);
  const tp = rel.filter((r) => r.defect && r[key]).length;
  const fn = rel.filter((r) => r.defect && !r[key]).length;
  const fp = rel.filter((r) => !r.defect && r[key]).length;
  const tn = rel.filter((r) => !r.defect && !r[key]).length;
  return {
    tp,
    fn,
    fp,
    tn,
    precision: tp + fp ? tp / (tp + fp) : 1,
    recall: tp + fn ? tp / (tp + fn) : 1,
  };
};
const shared = rows.filter((r) => r.regex !== null);
const result = {
  mutants: rows.map(({ insert, find, ...r }) => r),
  ast: score('ast'),
  astShared: score('ast', shared),
  regexShared: score('regex', shared),
};
mkdirSync(join(root, '.quality'), { recursive: true });
writeFileSync(
  join(root, '.quality/ast-eval.json'),
  JSON.stringify(result, null, 2) + '\n',
);
const mark = (v: boolean | null) => (v === null ? '–' : v ? 'yes' : 'no');
process.stdout.write(
  [
    'id   kind    rule                                  AST  regex  what',
    ...rows.map(
      (r) =>
        `${r.id.padEnd(4)} ${(r.defect ? 'defect' : 'safe').padEnd(7)} ${r.rule.padEnd(37)} ${mark(r.ast).padEnd(4)} ${mark(r.regex).padEnd(6)} ${r.what}`,
    ),
    '',
    `AST, all ${rows.length} mutants: ${JSON.stringify(result.ast)}`,
    `AST, ${shared.length} mutants with a stream-rule twin: ${JSON.stringify(result.astShared)}`,
    `regex stream rules, same ${shared.length}: ${JSON.stringify(result.regexShared)}`,
  ].join('\n') + '\n',
);
