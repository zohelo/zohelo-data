/*
What the checks of PUBL-011 and its other parts build: the given data and how a page is read.

Written by the architect before the code; it holds no case itself.
*/

import { clock, line, row, World } from '../programs.mjs';
export const RATE = 'gus:unemployment_rate';
export const EURO = 'eurostat:UNE_RT_M:PC_ACT';
export const TABLE = 'gold.fact_labour_monthly';
export const NOW = '2026-12-27T12:00:00Z';

export const unemployment = line('unemployment_rate', {
  name_en: 'Unemployment rate',
  name_pl: 'Stopa bezrobocia',
  areas: ['country', 'voivodeship'],
  keys: {
    [RATE]: { publisher: 'GUS', unit: 'percent', checked: '2026-12-23' },
    [EURO]: { publisher: 'Eurostat', unit: 'percent of the active', checked: '2026-12-20' },
  },
});
export const LINES = [
  unemployment,
  ...Array.from({ length: 12 }, (_, place) =>
    line(`bael:${place}`, { kpi: false, name_en: `Unemployment, group ${place}`, name_pl: `Bezrobocie, grupa ${place}`, firstYear: 2010 + place })
  ),
  line('employment_rate', { name_en: 'Employment rate', name_pl: 'Wskaźnik zatrudnienia' }),
  line('benefit', { name_en: 'Benefit paid', name_pl: 'Zasiłek z powodu bezrobocia', publisher: 'ZUS', firstYear: 2015, lastYear: 2015 }),
  line('population', { name_en: 'Population', name_pl: 'Ludność', subject: 'People', unit: 'persons' }),
];

/** Eleven months of 2026 and what must stay out of the answer. */
export function labour() {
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

export const world = () => new World({ lines: LINES, rows: { [TABLE]: labour() } });
export const values = (area, period, measure = 'unemployment_rate') =>
  `/api/programs/values?measure=${measure}&area=${encodeURIComponent(area)}&period=${encodeURIComponent(period)}`;

export const found = async (words) => {
  const { measures } = await world().json(`/api/programs/search?q=${encodeURIComponent(words)}`);
  return measures;
};
export const ids = async (words) => (await found(words)).map(({ id }) => id);

/** The values of Poland in 2026: how many, and how many facts beside each. */
export async function year() {
  const { status, measure, values: given } = await world().json(values('PL', '2026'));
  const facts = new Set(given.map((one) => Object.keys(one).filter((name) => name !== 'value').length));
  return `${status} ${measure}: ${given.length} values with ${[...facts].join(' or ')} facts each`;
}

export const periods = async (area, period) => {
  const { values: given } = await world().json(values(area, period));
  return given.map((one) => `${one.area} ${one.period} ${one.value}`);
};

/** What a refused request says, and what it touched. */
export async function closed(address, signed) {
  const here = world();
  const answer = await here.ask(address, { signed });
  const text = await answer.text();
  const told = /unemploy|bezrob|measure|gold/i.test(text) ? ', and something about the content' : '';
  return `${answer.status}${told}, ${here.questions.length + here.reads.length} reads`;
}

/** An address or a way of asking that does not exist. */
export async function none(address, method, body) {
  const here = world();
  const { status, error } = await here.json(address, { method, body });
  return `${status} ${error} ${here.questions.length} questions`;
}

export const wrong = async (address) => {
  const here = world();
  const { status, error } = await here.json(address);
  return `${status} ${error} ${here.questions.length} questions`;
};

export async function down() {
  const here = world();
  here.down = true;
  const { status, error } = await here.json(values('PL', '2026'));
  return `${status} ${error}`;
}

/** The frame of an answer. */
export async function frame() {
  const { headers } = await world().ask('/api/programs/search?q=benefit');
  return [headers.get('content-type')?.split(';')[0], headers.get('cache-control')];
}

/** The question itself: one, for the ten thousand values at most that an answer may hold. */
export async function question() {
  const here = world();
  await here.ask(values('PL,PL,DE', '2026'));
  return [here.questions.length, (here.questions[0].match(/'PL'/g) ?? []).length, /LIMIT 10000\b/i.test(here.questions[0])];
}

clock(NOW);
export const absent = '404 There is no such address. 0 questions';
