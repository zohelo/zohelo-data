/*
Scenario check of PUBL-034: search, describe, get values, and nothing else.

Written by the architect before the code. The names and the words of the answers stand in .assembly/agreed/:
portal/app/functions/api/programs/[action].js, portal/worker/src/programs/{ask,search,describe}.js. Copy these files as
they stand and fill in their functions; ask.js has its function ask already. Every request here goes through the door.
*/
import { Cases } from '../programs.mjs';
import { world, wrong } from '../worlds/programs_three_things.mjs';

const PROVES = ["portal/worker/src/programs/describe.js", "portal/app/functions/api/programs/[action].js", "portal/worker/src/programs/ask.js"];

const cases = new Cases();
const one = "S-PUBL-034-1";
const two = "S-PUBL-034-2";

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
await cases.same(two, 'describe an unknown measure', () => wrong('/api/programs/describe'), '404 There is no measure with this name. 0 questions');
cases.end();
