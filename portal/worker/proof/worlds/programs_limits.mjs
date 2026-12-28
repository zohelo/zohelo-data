/*
What the checks of PUBL-012 and its other parts build: the given data and how a page is read.

Written by the architect before the code; it holds no case itself.
*/

import { clock, line, load, row, World } from '../programs.mjs';
export const STATE = '_control/state/programs.json';
export const NOW = '2026-12-27T12:00:00Z';
export const CLOSED = '9 GB were read this month. Questions are answered again from 2027-01-01.';
export const RATES = 'gold.fact_finance_daily';
export const BIRTHS = 'gold.fact_people_annual';
export const AREAS = Array.from({ length: 16 }, (_, place) => `TERC:${String(2 * (place + 1)).padStart(2, '0')}`);

export const people = { gus: { publisher: 'GUS', unit: 'persons', checked: '2026-12-23' } };
export const LINES = [
  line('unemployment_rate'),
  line('unemployment_rate_eu'),
  line('Employment_rate'),
  line('employment'),
  line('fx_rate', { table: RATES, keys: { fx: { publisher: 'NBP', unit: 'PLN', checked: '2026-12-24' } } }),
  line('births', { table: BIRTHS, keys: people, unit: 'persons', ways: ['sum'], reason: 'Births are only added up.' }),
  line('deaths', { table: BIRTHS, keys: { d: people.gus }, unit: 'persons', ways: ['sum', 'average'], reason: '' }),
];

/** 25,000 days of one rate; births of 15 voivodeships in 2025 and of 12 in 2024. */
export function rows() {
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
export const ROWS = rows();
export const world = (more) => new World({ lines: LINES, rows: ROWS, ...more });
export const values = (measure, area, period, more = '') =>
  `/api/programs/values?measure=${measure}&area=${encodeURIComponent(area)}&period=${encodeURIComponent(period)}${more}`;
export const RATE_DAYS = values('fx_rate', 'US', '1950..2026');

/** Follows the addresses of the next part to the end. */
export async function parts() {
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

export async function beside(address, ...names) {
  const answer = await world().json(address);
  return names.map((name) => answer[name]);
}

export async function refused(address, here = world()) {
  const { status, error } = await here.json(address);
  return `${status} ${error}, ${here.questions.length} questions`;
}

export const totals = async (measure, area, period, way = 'sum') => (await world().json(values(measure, area, period, `&total=${way}`))).totals;

/** The state file after some questions, each of which reads 3 GB. */
export async function month(count, before) {
  const here = world({ bytes: 3_000_000_000 });
  if (before) here.files.set(STATE, JSON.stringify(before));
  const given = [];
  for (let time = 0; time < count; time += 1) given.push((await here.json(values('births', 'TERC:02', '2025'))).status);
  return { here, given: given.join(' '), state: JSON.parse(here.files.get(STATE) ?? '{}') };
}

/** Nine GB are read: what the next questions get, and how often the owner is told. */
export async function full() {
  const { here, given, state } = await month(5);
  const alerts = state.reason ? 1 : 0;
  const { error } = await here.json(values('births', 'TERC:02', '2025'));
  const stands = here.questions.length === 3 && here.written.filter((name) => name === STATE).length === 3;
  return `${given}: refused, ${alerts} alert${error === CLOSED && stands ? '' : `, ${error}, ${here.questions.length} questions`}`;
}

/** What still works while questions are refused. */
export async function free() {
  const { here } = await month(3);
  const answers = [await here.json('/api/programs/search?q=births'), await here.json('/api/programs/describe?measure=births')];
  return answers.map(({ status }) => status);
}

export async function newMonth() {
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
export async function least() {
  const here = world({ bytes: 5_000 });
  await here.json(values('births', 'TERC:02', '2025'));
  await here.json(values('births', "' --", '2025'));
  await here.json(values('births', 'TERC:02', '2025'));
  return JSON.parse(here.files.get(STATE) ?? '{}');
}

/** Many answers of the function for missing members, which this issue only asks. */
export async function sameAsRule() {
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
export async function near() {
  const [names] = await beside(values('unemploymnt_rate', 'PL', '2026'), 'nearest');
  return `"${names[0]}", ${names.length === 3 ? '...' : names.length}`;
}

/** The reason in quotes, as it stands in the answer. */
export async function reason() {
  const { error } = await world().json(values('unemployment_rate', 'PL,DE', '2026', '&total=sum'));
  return JSON.stringify(error);
}

/** Births of 15 voivodeships: their sum, and what is said beside it. */
export async function withOneMissing() {
  const [{ value, note }] = await totals('births', AREAS.join(','), '2025');
  return `${value === 1605 ? 'sum' : value}, "${note}"`;
}

clock(NOW);
export const fact = { unit: 'persons', date: '2026-12-23', source: 'GUS' };

export function order({ value, unit, period, date, source, note }) {
  return { value, unit, period, date, source, note };
}
