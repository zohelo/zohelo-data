/*
Scenario check of PUBL-011: search, describe, get values, and nothing else.

Written by the architect before the code. The names and the words of the answers stand in .assembly/agreed/:
portal/app/functions/api/programs/[action].js, portal/worker/src/programs/{ask,search,describe}.js. Copy these files as
they stand and fill in their functions; ask.js has its function ask already. Every request here goes through the door.
*/
import { Cases } from '../programs.mjs';
import { found, frame, ids } from '../worlds/programs_three_things.mjs';

const PROVES = ["portal/worker/src/programs/search.js", "portal/app/functions/api/programs/[action].js", "portal/worker/src/programs/ask.js"];

const cases = new Cases();
const one = "S-PUBL-011-1";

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
cases.end();
