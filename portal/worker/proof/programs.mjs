/*
What the scenario checks of the access for programs share (PUBL-011 to PUBL-013): the tables of Gold as a small
database, the storage as a list of texts, a clock that stands still, and the way through the door to the address.
*/
import { webcrypto } from 'node:crypto';
import { DatabaseSync } from 'node:sqlite';

const ROOT = new URL('../../../', import.meta.url);
const TEAM = 'team.example.cloudflareaccess.com';
const RSA = { name: 'RSASSA-PKCS1-v1_5', modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]), hash: 'SHA-256' };
const MEASURES = '06_published/portal/v1/measures.json';
const TABLES = 'https://api.sql.cloudflarestorage.com/';

const real = { Date, fetch: globalThis.fetch };
const pair = await webcrypto.subtle.generateKey(RSA, true, ['sign', 'verify']);
const jwk = { ...(await webcrypto.subtle.exportKey('jwk', pair.publicKey)), kid: 'key-1' };
const base64 = (value) => Buffer.from(value).toString('base64url');

/** A file of the portal by its path from the root of the repository. */
export const load = (path) => import(new URL(path, ROOT).href);

/** The clock stands at this time. */
export function clock(time) {
  const now = new real.Date(time).getTime();
  globalThis.Date = class extends real.Date {
    constructor(...given) {
      super(...(given.length ? given : [now]));
    }

    static now() {
      return now;
    }
  };
}

/** A pass of the door that ends so many seconds from now. */
export async function pass(seconds = 600) {
  const claims = { iss: `https://${TEAM}`, aud: ['application-a'], exp: Math.floor(Date.now() / 1000) + seconds, email: 'owner@example.com' };
  const text = `${base64(JSON.stringify({ alg: 'RS256', kid: 'key-1' }))}.${base64(JSON.stringify(claims))}`;
  const signature = await webcrypto.subtle.sign('RSASSA-PKCS1-v1_5', pair.privateKey, new TextEncoder().encode(text));
  return `${text}.${base64(new Uint8Array(signature))}`;
}

/** One line of measures.json; every part can be given. */
export function line(id, more = {}) {
  const origin = { publisher: 'GUS', unit: 'percent', checked: '2026-12-23' };
  return {
    id,
    kpi: true,
    name_en: id,
    name_pl: id,
    unit: 'percent',
    publisher: 'GUS',
    subject: 'Labour market',
    frequency: 'M',
    areas: ['country'],
    firstYear: 2004,
    lastYear: 2026,
    ways: [],
    reason: 'A rate cannot be added up.',
    public: true,
    table: 'gold.fact_labour_monthly',
    keys: { [`gus:${id}`]: origin },
    block: `gold.${id}`,
    ...more,
  };
}

/** One row of a table of facts: measure key, area, first day of the period, value, and more. */
export function row(measure, area, day, value, { frequency = 'M', status = 'ok', total = true, group = 'all' } = {}) {
  return { measure, area, day, value, frequency, status, total, series: `${measure}|${area}|${frequency}|${group}` };
}

/** Everything a request meets. rows: table to its rows; bytes: the amount that every question reads. */
export class World {
  constructor({ lines = [], rows = {}, bytes = 12_000_000 } = {}) {
    this.bytes = bytes;
    this.down = false;
    this.questions = [];
    this.files = new Map([[MEASURES, JSON.stringify({ made: '2026-12-27T03:42:00Z', measures: lines })]]);
    this.reads = [];
    this.written = [];
    this.base = new DatabaseSync(':memory:');
    this.base.exec("ATTACH ':memory:' AS gold; CREATE TABLE gold.dim_series (series_key TEXT PRIMARY KEY, is_total INTEGER)");
    for (const [table, held] of Object.entries(rows)) this.fill(table, held);
    this.env = {
      ACCESS_TEAM_DOMAIN: TEAM,
      ACCESS_APP_AUD: 'application-a',
      PORTAL_SIGNIN_ALLOWED_EMAILS: 'owner@example.com',
      PLATFORM_ACCOUNT_ID: 'account-1',
      TABLES_BUCKET: 'lake',
      TABLES_READ_TOKEN: 'key-1',
      LAKEHOUSE: {
        get: async (name) => {
          this.reads.push(name);
          const held = this.files.get(name);
          return held === undefined ? null : { text: async () => held, json: async () => JSON.parse(held) };
        },
        put: async (name, body) => {
          this.written.push(name);
          this.files.set(name, String(body));
        },
      },
    };
  }

  fill(table, rows) {
    this.base.exec(
      `CREATE TABLE ${table} (measure_key TEXT, geography_key TEXT, date_key TEXT, frequency TEXT, value REAL, observation_status_key TEXT, series_key TEXT)`
    );
    const one = this.base.prepare(`INSERT INTO ${table} VALUES (?, ?, ?, ?, ?, ?, ?)`);
    const series = this.base.prepare('INSERT OR IGNORE INTO gold.dim_series VALUES (?, ?)');
    this.base.exec('BEGIN');
    for (const held of rows) {
      one.run(held.measure, held.area, held.day, held.frequency, held.value, held.status, held.series);
      series.run(held.series, held.total ? 1 : 0);
    }
    this.base.exec('COMMIT');
  }

  /** What the network answers: the keys of the door, and the tables. */
  async network(address, given = {}) {
    const request = new Request(address, given);
    if (request.url.endsWith('/cdn-cgi/access/certs')) return Response.json({ keys: [jwk] });
    if (!request.url.startsWith(TABLES)) throw new Error(`nobody answers at ${request.url}`);
    const { query } = await request.json();
    this.questions.push(query);
    if (this.down) return Response.json({ success: false, errors: [{ message: 'gold is down' }], result: null }, { status: 500 });
    const plain = query.replace(/\bDATE\s+(?=')/gi, '');
    const rows = this.base.prepare(plain).all();
    return Response.json({ success: true, errors: [], result: { schema: [], rows, metrics: { bytes_scanned: this.bytes, files_scanned: 1 } } });
  }

  /** One request through the door. signed: a pass, or "" for none. */
  async ask(address, { signed, headers = {}, ...more } = {}) {
    globalThis.fetch = (...given) => this.network(...given);
    const given = signed === undefined ? await pass() : signed;
    const request = new Request(new URL(address, 'https://data.example.com'), {
      headers: { ...(given ? { 'cf-access-jwt-assertion': given } : {}), ...headers },
      ...more,
    });
    const [action, ...rest] = new URL(request.url).pathname.replace('/api/programs/', '').split('/');
    const file = action === 'mcp' ? 'mcp' : '[action]';
    const door = await load('portal/app/functions/_middleware.js');
    const route = await load(`portal/app/functions/api/programs/${encodeURIComponent(file)}.js`);
    const context = { request, env: this.env, params: { action }, waitUntil: () => undefined };
    if (rest.length) throw new Error(`${address} is no address of a program`);
    try {
      return await door.onRequest({ ...context, next: async () => route.onRequest(context) });
    } finally {
      globalThis.fetch = real.fetch;
    }
  }

  /** Status and content of one answer. */
  async json(address, more) {
    const answer = await this.ask(address, more);
    return { status: answer.status, ...(await answer.json()) };
  }
}

/** Counts the cases and prints them. */
export class Cases {
  constructor() {
    this.count = 0;
    this.failed = 0;
  }

  async same(scenario, words, find, expected) {
    this.count += 1;
    let found;
    try {
      found = await find();
    } catch (error) {
      found = `${error.name}: ${error.code ?? error.message}`;
    }
    const good = JSON.stringify(found) === JSON.stringify(expected);
    this.failed += good ? 0 : 1;
    const text = (value) => JSON.stringify(value)?.slice(0, 600);
    console.log(good ? `ok ${scenario} ${words}` : `FAILED ${scenario} ${words}, expected ${text(expected)}, found ${text(found)}`);
  }

  end() {
    console.log(`${this.count} cases, ${this.failed} failed`);
    process.exitCode = this.failed ? 1 : 0;
  }
}
