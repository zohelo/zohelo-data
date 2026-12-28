/*
Scenario check of PUBL-039: clear limits for programs.

Written by the architect before the code. The names and the words of the answers stand in .assembly/agreed/:
portal/worker/src/programs/{limits,nearest}.js, copy them as they stand and fill in their functions, and the part "From
PUBL-012 on" of portal/app/functions/api/programs/[action].js.
*/
import { Cases } from '../programs.mjs';
import { CLOSED, free, full, least, month, newMonth } from '../worlds/programs_limits.mjs';

const PROVES = ["portal/worker/src/programs/limits.js", "portal/app/functions/api/programs/[action].js"];

const cases = new Cases();
const four = "S-PUBL-039-4";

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
cases.end();
