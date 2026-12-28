/*
Scenario check of PUBL-037: clear limits for programs.

Written by the architect before the code. The names and the words of the answers stand in .assembly/agreed/:
portal/worker/src/programs/{limits,nearest}.js, copy them as they stand and fill in their functions, and the part "From
PUBL-012 on" of portal/app/functions/api/programs/[action].js.
*/
import { Cases, load } from '../programs.mjs';
import { beside, near, values } from '../worlds/programs_limits.mjs';

const PROVES = ["portal/worker/src/programs/nearest.js", "portal/app/functions/api/programs/[action].js"];

const cases = new Cases();
const two = "S-PUBL-037-2";

await cases.same(two, 'unemploymnt_rate', near, '"unemployment_rate", ...');
await cases.same(two, 'the whole answer', () => beside(values('unemploymnt_rate', 'PL', '2026'), 'status', 'error', 'nearest'), [
  404,
  'There is no measure with this name.',
  ['unemployment_rate', 'Employment_rate', 'unemployment_rate_eu'],
]);
await cases.same(two, 'describe', () => beside('/api/programs/describe?measure=BIRTH', 'status', 'nearest'), [404, ['births', 'deaths', 'fx_rate']]);
await cases.same(two, 'two names', async () => (await load('portal/worker/src/programs/nearest.js')).nearest('c', ['b', 'a']), ['a', 'b']);
cases.end();
