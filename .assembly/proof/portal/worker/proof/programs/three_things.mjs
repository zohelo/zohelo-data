/*
Scenario check of PUBL-011: search, describe, get values, and nothing else.

Written by the architect before the code. The names and the words of the answers stand in .assembly/agreed/:
portal/app/functions/api/programs/[action].js, portal/worker/src/programs/{ask,search,describe}.js. Copy these files as
they stand and fill in their functions; ask.js has its function ask already. Every request here goes through the door.
*/
import { Cases, clock, line, pass, row, World } from '../programs.mjs';

const PROVES = [
  'portal/worker/src/programs/ask.js',
  'portal/app/functions/api/programs/[action].js',
  'portal/worker/src/programs/search.js',
  'portal/worker/src/programs/describe.js',
];
const RATE = 'gus:unemployment_rate';
const EURO = 'eurostat:UNE_RT_M:PC_ACT';
const TABLE = 'gold.fact_labour_monthly';
const NOW = '2026-12-27T12:00:00Z';

const unemployment = line('unemployment_rate', {
  name_en: 'Unemployment rate',
  name_pl: 'Stopa bezrobocia',
  areas: ['country', 'voivodeship'],
  keys: {
    [RATE]: { publisher: 'GUS', unit: 'percent', checked: '2026-12-23' },
    [EURO]: { publisher: 'Eurostat', unit: 'percent of the active', checked: '2026-12-20' },
  },
});
const LINES = [
  unemployment,
  ...Array.from({ length: 12 }, (_, place) =>
    line(`bael:${place}`, { kpi: false, name_en: `Unemployment, group ${place}`, name_pl: `Bezrobocie, grupa ${place}`, firstYear: 2010 + place })
  ),
  line('employment_rate', { name_en: 'Employment rate', name_pl: 'Wskaźnik zatrudnienia' }),
  line('benefit', { name_en: 'Benefit paid', name_pl: 'Zasiłek z powodu bezrobocia', publisher: 'ZUS', firstYear: 2015, lastYear: 2015 }),
  line('population', { name_en: 'Population', name_pl: 'Ludność', subject: 'People', unit: 'persons' }),
];

/** Eleven months of 2026 and what must stay out of the answer. */
function labour() {
  const months = Array.from({ length: 11 }, (_, place) => `2026-${String(place + 1).padStart(2, '0')}-01`);
  return [
    ...months.map((day, place) => row(RATE, 'PL', day, 5 + (10 - place) / 10, { status: place === 10 ? 'provisional' : 'ok' })).reverse(),
    row(RATE, 'PL', '2025-12-01', 5.7),
    row(RATE, 'PL', '2027-01-01', 5.1),
    row(RATE, 'DE', '2026-01-01', 3.4),
    row(RATE, 'PL', '2026-01-01', 7.7, { total: false, group: 'women' }),
    row('gus:vacancies', 'PL', '2026-01-01', 90),
    row(EURO, 'CZ', '2026-10-01', 2.8, { status: 'estimated' }),
    row(EURO, 'CZ', '2026-07-01', 2.7, { frequency: 'Q' }),
    row(EURO, 'CZ', '2026-07-01', 2.6, { frequency: 'S' }),
    row(EURO, 'CZ', '2026-01-01', 2.5, { frequency: 'A' }),
    row(EURO, 'CZ', '2026-10-12', 2.4, { frequency: 'W' }),
    row(EURO, 'CZ', '2026-12-24', null, { frequency: 'D', status: 'confidential' }),
    row(EURO, 'SK', '2026-05-01', 5.5),
  ];
}

const world = () => new World({ lines: LINES, rows: { [TABLE]: labour() } });
const values = (area, period, measure = 'unemployment_rate') =>
  `/api/programs/values?measure=${measure}&area=${encodeURIComponent(area)}&period=${encodeURIComponent(period)}`;

const found = async (words) => {
  const { measures } = await world().json(`/api/programs/search?q=${encodeURIComponent(words)}`);
  return measures;
};
const ids = async (words) => (await found(words)).map(({ id }) => id);

/** The values of Poland in 2026: how many, and how many facts beside each. */
async function year() {
  const { status, measure, values: given } = await world().json(values('PL', '2026'));
  const facts = new Set(given.map((one) => Object.keys(one).filter((name) => name !== 'value').length));
  return `${status} ${measure}: ${given.length} values with ${[...facts].join(' or ')} facts each`;
}

const periods = async (area, period) => {
  const { values: given } = await world().json(values(area, period));
  return given.map((one) => `${one.area} ${one.period} ${one.value}`);
};

/** What a refused request says, and what it touched. */
async function closed(address, signed) {
  const here = world();
  const answer = await here.ask(address, { signed });
  const text = await answer.text();
  const told = /unemploy|bezrob|measure|gold/i.test(text) ? ', and something about the content' : '';
  return `${answer.status}${told}, ${here.questions.length + here.reads.length} reads`;
}

/** An address or a way of asking that does not exist. */
async function none(address, method, body) {
  const here = world();
  const { status, error } = await here.json(address, { method, body });
  return `${status} ${error} ${here.questions.length} questions`;
}

const wrong = async (address) => {
  const here = world();
  const { status, error } = await here.json(address);
  return `${status} ${error} ${here.questions.length} questions`;
};

async function down() {
  const here = world();
  here.down = true;
  const { status, error } = await here.json(values('PL', '2026'));
  return `${status} ${error}`;
}

/** The frame of an answer. */
async function frame() {
  const { headers } = await world().ask('/api/programs/search?q=benefit');
  return [headers.get('content-type')?.split(';')[0], headers.get('cache-control')];
}

/** The question itself: one, for the ten thousand values at most that an answer may hold. */
async function question() {
  const here = world();
  await here.ask(values('PL,PL,DE', '2026'));
  return [here.questions.length, (here.questions[0].match(/'PL'/g) ?? []).length, /LIMIT 10000\b/i.test(here.questions[0])];
}

clock(NOW);
const cases = new Cases();
const [one, two, three, four] = [1, 2, 3, 4].map((number) => `S-PUBL-011-${number}`);
const absent = '404 There is no such address. 0 questions';

await cases.same(one, 'bezrobocie', async () => `${(await found('bezrobocie')).length} measures`, '14 measures');
await cases.same(one, 'what is told', async () => (await found('bezrobocie'))[0], {
  id: 'unemployment_rate',
  name: 'Unemployment rate',
  name_pl: 'Stopa bezrobocia',
  unit: 'percent',
  publisher: 'GUS',
  years: '2004 to 2026',
});
await cases.same(one, 'every word counts', () => ids('STOPA bezrobocie'), ['unemployment_rate']);
await cases.same(one, 'without Polish marks', () => ids('zasilek'), ['benefit']);
await cases.same(one, 'with Polish marks', () => ids('ludność'), ['population']);
await cases.same(one, 'the key of a measure', () => ids('employment_rate'), ['employment_rate']);
await cases.same(one, 'publisher and subject', () => ids('zus labour'), ['benefit']);
await cases.same(one, 'the middle of a word', () => ids('ment'), []);
await cases.same(one, 'a short word counts in full', () => ids('stope'), []);
await cases.same(one, 'no word', () => ids(' , '), []);
await cases.same(one, 'the frame', frame, ['application/json', 'no-store']);
await cases.same(one, 'describe', () => world().json('/api/programs/describe?measure=unemployment_rate'), {
  status: 200,
  id: 'unemployment_rate',
  name: 'Unemployment rate',
  name_pl: 'Stopa bezrobocia',
  unit: 'percent',
  publisher: 'GUS',
  subject: 'Labour market',
  frequency: 'M',
  areas: ['country', 'voivodeship'],
  years: '2004 to 2026',
  total: { ways: [], reason: 'A rate cannot be added up.' },
});
await cases.same(two, 'PL, 2026', year, '200 unemployment_rate: 11 values with 6 facts each');
await cases.same(two, 'the newest value', async () => (await world().json(values('PL', '2026'))).values.at(-1), {
  value: 5,
  unit: 'percent',
  period: '2026-11',
  area: 'PL',
  status: 'provisional',
  date: '2026-12-23',
  source: 'GUS',
});
await cases.same(two, 'another publisher', async () => (await world().json(values('SK', '2026'))).values, [
  { value: 5.5, unit: 'percent of the active', period: '2026-05', area: 'SK', status: 'ok', date: '2026-12-20', source: 'Eurostat' },
]);
await cases.same(two, 'every frequency', () => periods('CZ', '2026'), [
  'CZ 2026 2.5',
  'CZ 2026-12-24 null',
  'CZ 2026-10 2.8',
  'CZ 2026-Q3 2.7',
  'CZ 2026-S2 2.6',
  'CZ 2026-10-12 2.4',
]);
await cases.same(two, 'one month', () => periods('PL', '2026-02'), ['PL 2026-02 5.9']);
await cases.same(two, 'one quarter', () => periods('PL', '2026-Q1'), ['PL 2026-01 6', 'PL 2026-02 5.9', 'PL 2026-03 5.8']);
await cases.same(two, 'half a year', async () => (await periods('PL', '2026-S2')).length, 5);
await cases.same(two, 'one day', () => periods('CZ', '2026-12-24'), ['CZ 2026-12-24 null']);
await cases.same(two, 'from and to', () => periods('PL', '2025-12..2026-Q1'), ['PL 2025-12 5.7', 'PL 2026-01 6', 'PL 2026-02 5.9', 'PL 2026-03 5.8']);
await cases.same(two, 'two areas', () => periods('PL,DE', '2026-01'), ['DE 2026-01 3.4', 'PL 2026-01 6']);
await cases.same(two, 'one question', question, [1, 1, true]);
await cases.same(two, 'an unknown measure', () => wrong(values('PL', '2026', 'nothing')), '404 There is no measure with this name. 0 questions');
await cases.same(two, 'describe an unknown measure', () => wrong('/api/programs/describe'), '404 There is no measure with this name. 0 questions');
await cases.same(two, 'SQL as an area', () => wrong(values("PL' OR 1=1 --", '2026')), '400 This area is not known. 0 questions');
await cases.same(two, 'no area', () => wrong(values('', '2026')), '400 This area is not known. 0 questions');
await cases.same(two, 'SQL as a period', () => wrong(values('PL', "2026' OR 1=1 --")), '400 This period is not known. 0 questions');
await cases.same(two, 'month 13', () => wrong(values('PL', '2026-13')), '400 This period is not known. 0 questions');
await cases.same(two, 'no period', () => wrong(values('PL', '')), '400 This period is not known. 0 questions');
await cases.same(two, 'the tables are down', down, '503 The tables do not answer now. Try again later.');
await cases.same(three, 'no key', () => closed('/api/programs/search?q=bezrobocie', ''), '401, 0 reads');
await cases.same(three, 'no key, values', () => closed(values('PL', '2026'), ''), '401, 0 reads');
await cases.same(three, 'a withdrawn key', async () => closed(values('PL', '2026'), await pass(-60)), '401, 0 reads');
await cases.same(four, 'POST /api/programs/sql', () => none('/api/programs/sql', 'POST', 'SELECT 1'), absent);
await cases.same(four, 'GET /api/programs/sql', () => none('/api/programs/sql?q=SELECT', 'GET'), absent);
for (const method of ['POST', 'PUT', 'DELETE']) {
  await cases.same(four, `${method} values`, () => none(values('PL', '2026'), method), absent);
}
cases.end();
