/*
Scenario check of PUBL-038: clear limits for programs.

Written by the architect before the code. The names and the words of the answers stand in .assembly/agreed/:
portal/worker/src/programs/{limits,nearest}.js, copy them as they stand and fill in their functions, and the part "From
PUBL-012 on" of portal/app/functions/api/programs/[action].js.
*/
import { Cases, line } from '../programs.mjs';
import { AREAS, RATES, RATE_DAYS, fact, order, people, reason, refused, sameAsRule, totals, values, withOneMissing, world } from '../worlds/programs_limits.mjs';

const PROVES = ["portal/worker/src/programs/limits.js", "portal/app/functions/api/programs/[action].js"];

const cases = new Cases();
const three = "S-PUBL-038-3";
const five = "S-PUBL-038-5";

await cases.same(three, 'sum of a rate', reason, '"A rate cannot be added up."');
await cases.same(three, 'nothing is asked', () => refused(values('unemployment_rate', 'PL,DE', '2026', '&total=sum')), '400 A rate cannot be added up., 0 questions');
await cases.same(three, 'average of births', () => refused(values('births', 'TERC:02', '2025', '&total=average')), '400 Births are only added up., 0 questions');
await cases.same(three, 'another way', () => refused(values('births', 'TERC:02', '2025', '&total=last')), '400 Births are only added up., 0 questions');
await cases.same(three, 'too many values', () => refused(`${RATE_DAYS.replace('fx_rate', 'fx_all')}&total=sum`, world({
  lines: [line('fx_all', { table: RATES, keys: { fx: people.gus }, ways: ['sum'] })],
})), '400 A total is made from at most 10,000 values. Ask for fewer., 1 questions');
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
