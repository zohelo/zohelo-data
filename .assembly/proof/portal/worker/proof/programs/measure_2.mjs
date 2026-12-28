/*
Scenario check of PUBL-033 and the measurement itself: how fast and how dear is one question of a program.

Written by the architect before the code. portal/worker/src/programs/ask.js holds the agreed name ask. Without words
behind it this file proves ask.js with recorded answers. The architect measures by hand, with a key that can only read:

  PLATFORM_ACCOUNT_ID=... TABLES_BUCKET=... TABLES_WAREHOUSE=... TABLES_READ_TOKEN=... ANALYTICS_READ_TOKEN=... \
    node portal/worker/proof/programs/measure.mjs gold.<table> <measure key> <area>

The requests to the catalogue stand in no answer; Cloudflare counts them, and other work on the same table counts too.
*/

import { count, failed, lines, many, measure, same } from '../worlds/programs_measure.mjs';

const PROVES = ["portal/worker/src/programs/ask.js"];

async function prove() {
  const one = "S-PUBL-033-1";
const two = "S-PUBL-033-2";
const three = "S-PUBL-033-3";
  const mixed = [...many(5, 6, 212_000_000), ...many(95, 2.4)];
  await same(two, '2.4 s, 2 requests', async () => (await lines(mixed, 200))[2], 'goes on');
  await same(two, 'just at the limits', async () => (await lines(many(100, 3), 1000))[2], 'goes on');
  await same(three, '5 s', async () => (await lines(many(100, 5), 200))[2], 'back to the architect: 5 s, the limit is 3 s');
  await same(three, '2 s, 12 requests', async () => (await lines(many(100, 2), 1200))[2], 'back to the architect: 12 requests, the limit is 10');
  await same(
    three,
    'both missed',
    async () => (await lines(many(100, 5), 1200))[2],
    'back to the architect: 5 s, the limit is 3 s; 12 requests, the limit is 10',
  );
  console.log(`${count} cases, ${failed} failed`);
  return failed ? 1 : 0;
}

if (process.argv.length > 2) await measure(...process.argv.slice(2));
else process.exitCode = await prove();
