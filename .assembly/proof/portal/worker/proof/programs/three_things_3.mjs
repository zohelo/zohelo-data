/*
Scenario check of PUBL-035: search, describe, get values, and nothing else.

Written by the architect before the code. The names and the words of the answers stand in .assembly/agreed/:
portal/app/functions/api/programs/[action].js, portal/worker/src/programs/{ask,search,describe}.js. Copy these files as
they stand and fill in their functions; ask.js has its function ask already. Every request here goes through the door.
*/
import { Cases } from '../programs.mjs';
import { down, periods, question, values, world, wrong, year } from '../worlds/programs_three_things.mjs';

const PROVES = ["portal/worker/src/programs/ask.js", "portal/app/functions/api/programs/[action].js"];

const cases = new Cases();
const two = "S-PUBL-035-2";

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
await cases.same(two, 'SQL as an area', () => wrong(values("PL' OR 1=1 --", '2026')), '400 This area is not known. 0 questions');
await cases.same(two, 'no area', () => wrong(values('', '2026')), '400 This area is not known. 0 questions');
await cases.same(two, 'SQL as a period', () => wrong(values('PL', "2026' OR 1=1 --")), '400 This period is not known. 0 questions');
await cases.same(two, 'month 13', () => wrong(values('PL', '2026-13')), '400 This period is not known. 0 questions');
await cases.same(two, 'no period', () => wrong(values('PL', '')), '400 This period is not known. 0 questions');
await cases.same(two, 'the tables are down', down, '503 The tables do not answer now. Try again later.');
cases.end();
