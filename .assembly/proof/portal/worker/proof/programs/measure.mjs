/*
Scenario check of PUBL-010 and the measurement itself: how fast and how dear is one question of a program.

Written by the architect before the code. portal/worker/src/programs/ask.js holds the agreed name ask. Without words
behind it this file proves ask.js with recorded answers. The architect measures by hand, with a key that can only read:

  PLATFORM_ACCOUNT_ID=... TABLES_BUCKET=... TABLES_WAREHOUSE=... TABLES_READ_TOKEN=... ANALYTICS_READ_TOKEN=... \
    node portal/worker/proof/programs/measure.mjs gold.<table> <measure key> <area>

The requests to the catalogue stand in no answer; Cloudflare counts them, and other work on the same table counts too.
*/
const PROVES = ['portal/worker/src/programs/ask.js'];

const ROOT = new URL('../../../../', import.meta.url);
const ENV = { PLATFORM_ACCOUNT_ID: 'account-1', TABLES_BUCKET: 'lake', TABLES_READ_TOKEN: 'key-1' };
const TIMES = 100;
const LIMITS = { seconds: 3, requests: 10 };
const SQL = "SELECT value FROM gold.fact_x WHERE measure_key = 'm' LIMIT 100";

const short = (number) => String(Math.round(number * 10) / 10);

/** The time that 95 of 100 answers need at most. */
const share = (times) => times.toSorted((one, two) => one - two)[Math.ceil(times.length * 0.95) - 1];

/** What is printed: the numbers, the amount read, and the judgement. */
function judge(answers, requests) {
  const seconds = share(answers.map((answer) => answer.seconds));
  const each = requests / answers.length;
  const read = answers.reduce((sum, answer) => sum + answer.bytes, 0) / answers.length / 1e6;
  const missed = [];
  if (seconds > LIMITS.seconds) missed.push(`${short(seconds)} s, the limit is ${LIMITS.seconds} s`);
  if (each > LIMITS.requests) missed.push(`${short(each)} requests, the limit is ${LIMITS.requests}`);
  return [
    `95th time ${short(seconds)} s, ${short(each)} requests`,
    `${short(read)} MB read per question`,
    missed.length ? `back to the architect: ${missed.join('; ')}` : 'goes on',
  ];
}

const load = async () => (await import(new URL('portal/worker/src/programs/ask.js', ROOT).href)).ask;

/** Cloudflare's count of the requests to the catalogue for one table between two times. */
async function counted(table, from, to) {
  const [namespace, name] = table.split('.');
  const filter = `warehouseName: "${process.env.TABLES_WAREHOUSE}", namespaceName: "${namespace}", tableName: "${name}", datetime_geq: "${from}", datetime_leq: "${to}"`;
  const query = `{ viewer { accounts(filter: { accountTag: "${process.env.PLATFORM_ACCOUNT_ID}" }) { r2CatalogDataOperationsAdaptiveGroups(limit: 10000, filter: { ${filter} }) { count } } } }`;
  const answer = await fetch('https://api.cloudflare.com/client/v4/graphql', {
    method: 'POST',
    headers: { authorization: `Bearer ${process.env.ANALYTICS_READ_TOKEN}`, 'content-type': 'application/json' },
    body: JSON.stringify({ query }),
  });
  const { data, errors } = await answer.json();
  if (errors?.length) throw new Error(errors[0].message);
  return data.viewer.accounts[0].r2CatalogDataOperationsAdaptiveGroups.reduce((sum, group) => sum + group.count, 0);
}

/** The measurement by hand. */
async function measure(table, key, area) {
  const ask = await load();
  const sql = `SELECT date_key, value FROM ${table} WHERE measure_key = '${key}' AND geography_key = '${area}' LIMIT 10000`;
  const from = new Date().toISOString();
  const answers = [];
  for (let time = 0; time < TIMES; time += 1) answers.push(await ask(sql, process.env));
  const to = new Date().toISOString();
  console.log(`${answers[0].rows.length} values per question; the count of the catalogue follows in 10 minutes`);
  await new Promise((end) => setTimeout(end, 600_000));
  for (const line of judge(answers, await counted(table, from, to))) console.log(line);
}

/** Asks the recorded answers one after the other: seconds, amount read and status of each. */
async function recorded(answers, { requests = 0, body } = {}) {
  const real = { fetch: globalThis.fetch, now: performance.now };
  const sent = [];
  let clock = 5000;
  performance.now = () => clock;
  globalThis.fetch = async (address, given = {}) => {
    const { seconds, bytes = 12_000_000, status = 200 } = answers[sent.length];
    sent.push(new Request(address, given));
    clock += seconds * 400;
    const text = body ?? { success: true, errors: [], result: { schema: [{ name: 'value' }], rows: [{ value: 5 }], metrics: { bytes_scanned: bytes, files_scanned: 1 } } };
    const answer = Response.json(text, { status });
    const read = answer.text.bind(answer);
    const late = async () => {
      clock += seconds * 600;
      return read();
    };
    answer.text = late;
    answer.json = async () => JSON.parse(await late());
    return answer;
  };
  try {
    const ask = await load();
    const given = [];
    for (let time = 0; time < answers.length; time += 1) given.push(await ask(SQL, ENV));
    return { lines: judge(given, requests), given, sent };
  } finally {
    globalThis.fetch = real.fetch;
    performance.now = real.now;
  }
}

const many = (count, seconds, bytes) => Array.from({ length: count }, () => ({ seconds, bytes }));
const lines = async (answers, requests) => (await recorded(answers, { requests })).lines;

/** What one question sends. */
async function question() {
  const { sent } = await recorded(many(1, 1));
  const [request] = sent;
  const { authorization, 'content-type': type } = Object.fromEntries(request.headers);
  return [sent.length, request.method, request.url, authorization, type, await request.text()];
}

/** The words of the error, when the tables refuse. */
async function refused(status, body) {
  try {
    await recorded([{ seconds: 1, status }], { body });
  } catch (error) {
    return error.message;
  }
  return 'no error';
}

let count = 0;
let failed = 0;
async function same(scenario, words, found, expected) {
  count += 1;
  let given;
  try {
    given = await found();
  } catch (error) {
    given = `${error.name}: ${error.message}`;
  }
  const good = JSON.stringify(given) === JSON.stringify(expected);
  failed += good ? 0 : 1;
  console.log(good ? `ok ${scenario} ${words}` : `FAILED ${scenario} ${words}, expected ${JSON.stringify(expected)}, found ${JSON.stringify(given)}`);
}

async function prove() {
  const [one, two, three] = [1, 2, 3].map((number) => `S-PUBL-010-${number}`);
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
