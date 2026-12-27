/*
Scenario check of PUBL-012: clear limits for programs.

Written by the architect before the code. The names and the words of the answers stand in .assembly/agreed/:
portal/worker/src/programs/{limits,nearest}.js, copy them as they stand and fill in their functions, and the part "From
PUBL-012 on" of portal/app/functions/api/programs/[action].js.
*/
import { Cases, clock, line, load, row, World } from '../programs.mjs';

const PROVES = [
  'portal/app/functions/api/programs/[action].js',
  'portal/worker/src/programs/limits.js',
  'portal/worker/src/programs/nearest.js',
];
const STATE = '_control/state/programs.json';
const NOW = '2026-12-27T12:00:00Z';
const CLOSED = '9 GB were read this month. Questions are answered again from 2027-01-01.';
const RATES = 'gold.fact_finance_daily';
const BIRTHS = 'gold.fact_people_annual';
const AREAS = Array.from({ length: 16 }, (_, place) => `TERC:${String(2 * (place + 1)).padStart(2, '0')}`);

const people = { gus: { publisher: 'GUS', unit: 'persons', checked: '2026-12-23' } };
const LINES = [
  line('unemployment_rate'),
  line('unemployment_rate_eu'),
  line('Employment_rate'),
  line('employment'),
  line('fx_rate', { table: RATES, keys: { fx: { publisher: 'NBP', unit: 'PLN', checked: '2026-12-24' } } }),
  line('births', { table: BIRTHS, keys: people, unit: 'persons', ways: ['sum'], reason: 'Births are only added up.' }),
  line('deaths', { table: BIRTHS, keys: { d: people.gus }, unit: 'persons', ways: ['sum', 'average'], reason: '' }),
];

/** 25,000 days of one rate; births of 15 voivodeships in 2025 and of 12 in 2024. */
function rows() {
  const start = Date.UTC(1950, 0, 1);
  const days = Array.from({ length: 25_000 }, (_, place) => new Date(start + place * 86_400_000).toISOString().slice(0, 10));
  const born = (count, day) => AREAS.map((area, place) => row('gus', area, day, place < count ? 100 + place : null, { frequency: 'A' }));
  return {
    [RATES]: days.map((day, place) => row('fx', 'US', day, place, { frequency: 'D' })),
    [BIRTHS]: [
      ...born(15, '2025-01-01'),
      ...born(12, '2024-01-01').slice(0, 12),
      ...born(16, '2023-01-01'),
      ...AREAS.slice(0, 4).map((area, place) => row('d', area, '2025-01-01', 10 * (place + 1), { frequency: 'A' })),
    ],
  };
}
const ROWS = rows();
const world = (more) => new World({ lines: LINES, rows: ROWS, ...more });
const values = (measure, area, period, more = '') =>
  `/api/programs/values?measure=${measure}&area=${encodeURIComponent(area)}&period=${encodeURIComponent(period)}${more}`;
const RATE_DAYS = values('fx_rate', 'US', '1950..2026');

/** Follows the addresses of the next part to the end. */
async function parts() {
  const here = world();
  const seen = [];
  const counts = [];
  let address = RATE_DAYS;
  while (address && counts.length < 9) {
    const answer = await here.json(address);
    counts.push(answer.values.length.toLocaleString('en-US'));
    seen.push(...answer.values.map(({ value }) => value));
    address = answer.next;
  }
  return `${counts.join(', ')}${new Set(seen).size === 25_000 ? '' : ', and some twice or never'}`;
}

async function beside(address, ...names) {
  const answer = await world().json(address);
  return names.map((name) => answer[name]);
}

async function refused(address, here = world()) {
  const { status, error } = await here.json(address);
  return `${status} ${error}, ${here.questions.length} questions`;
}

const totals = async (measure, area, period, way = 'sum') => (await world().json(values(measure, area, period, `&total=${way}`))).totals;

/** The state file after some questions, each of which reads 3 GB. */
async function month(count, before) {
  const here = world({ bytes: 3_000_000_000 });
  if (before) here.files.set(STATE, JSON.stringify(before));
  const given = [];
  for (let time = 0; time < count; time += 1) given.push((await here.json(values('births', 'TERC:02', '2025'))).status);
  return { here, given: given.join(' '), state: JSON.parse(here.files.get(STATE) ?? '{}') };
}

/** Nine GB are read: what the next questions get, and how often the owner is told. */
async function full() {
  const { here, given, state } = await month(5);
  const alerts = state.reason ? 1 : 0;
  const { error } = await here.json(values('births', 'TERC:02', '2025'));
  const stands = here.questions.length === 3 && here.written.filter((name) => name === STATE).length === 3;
  return `${given}: refused, ${alerts} alert${error === CLOSED && stands ? '' : `, ${error}, ${here.questions.length} questions`}`;
}

/** What still works while questions are refused. */
async function free() {
  const { here } = await month(3);
  const answers = [await here.json('/api/programs/search?q=births'), await here.json('/api/programs/describe?measure=births')];
  return answers.map(({ status }) => status);
}

async function newMonth() {
  const { here } = await month(3);
  clock('2027-01-01T00:00:10Z');
  try {
    const { status } = await here.json(values('births', 'TERC:02', '2025'));
    return [status, JSON.parse(here.files.get(STATE))];
  } finally {
    clock(NOW);
  }
}

/** The least that a question counts, and that a refused question for a wrong area counts nothing. */
async function least() {
  const here = world({ bytes: 5_000 });
  await here.json(values('births', 'TERC:02', '2025'));
  await here.json(values('births', "' --", '2025'));
  await here.json(values('births', 'TERC:02', '2025'));
  return JSON.parse(here.files.get(STATE) ?? '{}');
}

/** Many answers of the function for missing members, which this issue only asks. */
async function sameAsRule() {
  const { missingMembers } = await load('portal/app/src/kpis/missingMembers.ts');
  const limits = await load('portal/worker/src/programs/limits.js');
  const births = LINES.find(({ id }) => id === 'births');
  const wrong = [];
  for (let present = 1; present <= 16; present += 1) {
    const given = AREAS.slice(0, present).map((area) => ({ value: 2, unit: 'persons', period: '2025', area, status: 'ok', date: '2026-12-23', source: 'GUS' }));
    const [found] = limits.total(given, AREAS, 'sum', births);
    const rule = missingMembers(present, 16);
    const right = rule.shown ? found.value === 2 * present && found.note === rule.note : found.value === null && found.note === rule.reason;
    if (!right) wrong.push(present);
  }
  return wrong;
}

/** The first of the three nearest names, and that there are three. */
async function near() {
  const [names] = await beside(values('unemploymnt_rate', 'PL', '2026'), 'nearest');
  return `"${names[0]}", ${names.length === 3 ? '...' : names.length}`;
}

/** The reason in quotes, as it stands in the answer. */
async function reason() {
  const { error } = await world().json(values('unemployment_rate', 'PL,DE', '2026', '&total=sum'));
  return JSON.stringify(error);
}

/** Births of 15 voivodeships: their sum, and what is said beside it. */
async function withOneMissing() {
  const [{ value, note }] = await totals('births', AREAS.join(','), '2025');
  return `${value === 1605 ? 'sum' : value}, "${note}"`;
}

clock(NOW);
const cases = new Cases();
const [one, two, three, four, five] = [1, 2, 3, 4, 5].map((number) => `S-PUBL-012-${number}`);
const fact = { unit: 'persons', date: '2026-12-23', source: 'GUS' };

await cases.same(one, '25,000', parts, '10,000, 10,000, 5,000');
await cases.same(one, 'the first part', () => beside(RATE_DAYS, 'status', 'in_all', 'next'), [
  200,
  '25,000 in all',
  '/api/programs/values?measure=fx_rate&area=US&period=1950..2026&skip=10000',
]);
await cases.same(one, 'the last part', () => beside(`${RATE_DAYS}&skip=20000`, 'in_all', 'next'), ['25,000 in all', '']);
await cases.same(one, 'just 10,000', () => beside(`${RATE_DAYS}&skip=15000`, 'in_all', 'next'), ['25,000 in all', '']);
await cases.same(one, 'a small answer', () => beside(values('births', 'TERC:02', '2025'), 'in_all', 'next'), ['1 in all', '']);
await cases.same(one, 'no value', () => beside(values('births', 'PL', '2025'), 'values', 'in_all', 'next'), [[], '0 in all', '']);
for (const skip of ['-1', '1.5', '1;', 'x']) {
  const address = `${RATE_DAYS}&skip=${encodeURIComponent(skip)}`;
  await cases.same(one, `skip=${skip}`, () => refused(address), '400 This part is not known., 0 questions');
}
await cases.same(two, 'unemploymnt_rate', near, '"unemployment_rate", ...');
await cases.same(two, 'the whole answer', () => beside(values('unemploymnt_rate', 'PL', '2026'), 'status', 'error', 'nearest'), [
  404,
  'There is no measure with this name.',
  ['unemployment_rate', 'Employment_rate', 'unemployment_rate_eu'],
]);
await cases.same(two, 'describe', () => beside('/api/programs/describe?measure=BIRTH', 'status', 'nearest'), [404, ['births', 'deaths', 'fx_rate']]);
await cases.same(two, 'two names', async () => (await load('portal/worker/src/programs/nearest.js')).nearest('c', ['b', 'a']), ['a', 'b']);
await cases.same(three, 'sum of a rate', reason, '"A rate cannot be added up."');
await cases.same(three, 'nothing is asked', () => refused(values('unemployment_rate', 'PL,DE', '2026', '&total=sum')), '400 A rate cannot be added up., 0 questions');
await cases.same(three, 'average of births', () => refused(values('births', 'TERC:02', '2025', '&total=average')), '400 Births are only added up., 0 questions');
await cases.same(three, 'another way', () => refused(values('births', 'TERC:02', '2025', '&total=last')), '400 Births are only added up., 0 questions');
await cases.same(three, 'too many values', () => refused(`${RATE_DAYS.replace('fx_rate', 'fx_all')}&total=sum`, world({
  lines: [line('fx_all', { table: RATES, keys: { fx: people.gus }, ways: ['sum'] })],
})), '400 A total is made from at most 10,000 values. Ask for fewer., 1 questions');
await cases.same(four, '9 GB', full, '200 200 200 429 429: refused, 1 alert');
await cases.same(four, 'the words for the owner', async () => (await month(3)).state, {
  month: '2026-12',
  bytes: 9_000_000_000,
  source: 'programs',
  state: 'failed',
  reason: CLOSED,
});
await cases.same(four, 'under 9 GB', async () => (await month(2)).state, { month: '2026-12', bytes: 6_000_000_000 });
await cases.same(four, 'search and describe', free, [200, 200]);
await cases.same(four, 'the next month', newMonth, [200, { month: '2027-01', bytes: 3_000_000_000 }]);
await cases.same(four, 'the least of a question', least, { month: '2026-12', bytes: 20_000_000 });
await cases.same(five, '15 of 16', withOneMissing, 'sum, "1 of 16 missing"');
await cases.same(five, 'the whole total', () => totals('births', AREAS.join(','), '2025'), [{ value: 1605, ...fact, period: '2025', note: '1 of 16 missing' }].map(order));
await cases.same(five, '12 of 16 and all', () => totals('births', AREAS.join(','), '2023..2024'), [
  { value: 1720, ...fact, period: '2023', note: '' },
  { value: null, ...fact, period: '2024', note: 'no total: 25 percent missing' },
].map(order));
await cases.same(five, 'an area named twice', () => totals('deaths', 'TERC:02,TERC:04,TERC:02', '2025'), [{ value: 30, ...fact, period: '2025', note: '' }].map(order));
await cases.same(five, 'average', () => totals('deaths', AREAS.slice(0, 4).join(','), '2025', 'average'), [{ value: 25, ...fact, period: '2025', note: '' }].map(order));
await cases.same(five, 'the rule for missing members', sameAsRule, []);
cases.end();

function order({ value, unit, period, date, source, note }) {
  return { value, unit, period, date, source, note };
}
