/*
What the checks of PUBL-010 and its other parts build: the given data and how a page is read.

Written by the architect before the code; it holds no case itself.
*/

export const ROOT = new URL('../../../../', import.meta.url);
export const ENV = { PLATFORM_ACCOUNT_ID: 'account-1', TABLES_BUCKET: 'lake', TABLES_READ_TOKEN: 'key-1' };
export const TIMES = 100;
export const LIMITS = { seconds: 3, requests: 10 };
export const SQL = "SELECT value FROM gold.fact_x WHERE measure_key = 'm' LIMIT 100";

export const short = (number) => String(Math.round(number * 10) / 10);

/** The time that 95 of 100 answers need at most. */
export const share = (times) => times.toSorted((one, two) => one - two)[Math.ceil(times.length * 0.95) - 1];

/** What is printed: the numbers, the amount read, and the judgement. */
export function judge(answers, requests) {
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

export const load = async () => (await import(new URL('portal/worker/src/programs/ask.js', ROOT).href)).ask;

/** Cloudflare's count of the requests to the catalogue for one table between two times. */
export async function counted(table, from, to) {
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
export async function measure(table, key, area) {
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
export async function recorded(answers, { requests = 0, body } = {}) {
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

export const many = (count, seconds, bytes) => Array.from({ length: count }, () => ({ seconds, bytes }));
export const lines = async (answers, requests) => (await recorded(answers, { requests })).lines;

/** What one question sends. */
export async function question() {
  const { sent } = await recorded(many(1, 1));
  const [request] = sent;
  const { authorization, 'content-type': type } = Object.fromEntries(request.headers);
  return [sent.length, request.method, request.url, authorization, type, await request.text()];
}

/** The words of the error, when the tables refuse. */
export async function refused(status, body) {
  try {
    await recorded([{ seconds: 1, status }], { body });
  } catch (error) {
    return error.message;
  }
  return 'no error';
}

export let count = 0;
export let failed = 0;
export async function same(scenario, words, found, expected) {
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
