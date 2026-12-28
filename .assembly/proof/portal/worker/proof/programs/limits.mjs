/*
Scenario check of PUBL-012: clear limits for programs.

Written by the architect before the code. The names and the words of the answers stand in .assembly/agreed/:
portal/worker/src/programs/{limits,nearest}.js, copy them as they stand and fill in their functions, and the part "From
PUBL-012 on" of portal/app/functions/api/programs/[action].js.
*/
import { Cases } from '../programs.mjs';
import { RATE_DAYS, beside, parts, refused, values } from '../worlds/programs_limits.mjs';

const PROVES = ["portal/worker/src/programs/limits.js", "portal/app/functions/api/programs/[action].js"];

const cases = new Cases();
const one = "S-PUBL-012-1";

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
cases.end();
