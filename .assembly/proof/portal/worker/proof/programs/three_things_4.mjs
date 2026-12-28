/*
Scenario check of PUBL-036: search, describe, get values, and nothing else.

Written by the architect before the code. The names and the words of the answers stand in .assembly/agreed/:
portal/app/functions/api/programs/[action].js, portal/worker/src/programs/{ask,search,describe}.js. Copy these files as
they stand and fill in their functions; ask.js has its function ask already. Every request here goes through the door.
*/
import { Cases, pass } from '../programs.mjs';
import { absent, closed, none, values } from '../worlds/programs_three_things.mjs';

const PROVES = ["portal/app/functions/api/programs/[action].js", "portal/worker/src/programs/ask.js"];

const cases = new Cases();
const three = "S-PUBL-036-3";
const four = "S-PUBL-036-4";

await cases.same(three, 'no key', () => closed('/api/programs/search?q=bezrobocie', ''), '401, 0 reads');
await cases.same(three, 'no key, values', () => closed(values('PL', '2026'), ''), '401, 0 reads');
await cases.same(three, 'a withdrawn key', async () => closed(values('PL', '2026'), await pass(-60)), '401, 0 reads');
await cases.same(four, 'POST /api/programs/sql', () => none('/api/programs/sql', 'POST', 'SELECT 1'), absent);
await cases.same(four, 'GET /api/programs/sql', () => none('/api/programs/sql?q=SELECT', 'GET'), absent);
for (const method of ['POST', 'PUT', 'DELETE']) {
  await cases.same(four, `${method} values`, () => none(values('PL', '2026'), method), absent);
}
cases.end();
