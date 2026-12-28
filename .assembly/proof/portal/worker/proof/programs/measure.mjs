/*
Scenario check of PUBL-010 and the measurement itself: how fast and how dear is one question of a program.

Written by the architect before the code. portal/worker/src/programs/ask.js holds the agreed name ask. Without words
behind it this file proves ask.js with recorded answers. The architect measures by hand, with a key that can only read:

  PLATFORM_ACCOUNT_ID=... TABLES_BUCKET=... TABLES_WAREHOUSE=... TABLES_READ_TOKEN=... ANALYTICS_READ_TOKEN=... \
    node portal/worker/proof/programs/measure.mjs gold.<table> <measure key> <area>

The requests to the catalogue stand in no answer; Cloudflare counts them, and other work on the same table counts too.
*/

import { SQL, count, failed, lines, many, measure, question, recorded, refused, same } from '../worlds/programs_measure.mjs';

const PROVES = ["portal/worker/src/programs/ask.js"];

async function prove() {
  const one = "S-PUBL-010-1";
const two = "S-PUBL-010-2";
  const mixed = [...many(5, 6, 212_000_000), ...many(95, 2.4)];
  await same(one, '95 answers in 2.4 s, 5 in 6 s; 2 requests each', async () => (await lines(mixed, 200))[0], '95th time 2.4 s, 2 requests');
  await same(one, 'the amount read', async () => (await lines(mixed, 200))[1], '22 MB read per question');
  await same(one, '94 answers in 2.4 s, 6 in 6 s', async () => (await lines([...many(94, 2.4), ...many(6, 6)], 200))[0], '95th time 6 s, 2 requests');
  await same(one, 'the rows', async () => (await recorded(many(1, 1))).given[0].rows, [{ value: 5 }]);
  await same(one, 'one question', question, [
    1,
    'POST',
    'https://api.sql.cloudflarestorage.com/api/v1/accounts/account-1/basin-sql/query/lake',
    'Bearer key-1',
    'application/json',
    JSON.stringify({ query: SQL }),
  ]);
  const secret = { success: false, errors: [{ message: 'key-1 cannot read gold.fact_x' }], result: null };
  await same(one, 'the tables refuse', () => refused(403, secret), 'the tables did not answer: 403');
  await same(one, 'an answer that is no success', () => refused(200, secret), 'the tables did not answer: 200');
  console.log(`${count} cases, ${failed} failed`);
  return failed ? 1 : 0;
}

if (process.argv.length > 2) await measure(...process.argv.slice(2));
else process.exitCode = await prove();
