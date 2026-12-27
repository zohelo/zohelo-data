/*
Scenario check of PUBL-013: the way in for AI assistants.

Written by the architect before the code. The names and the words of the answers stand in .assembly/agreed/:
portal/app/functions/api/programs/mcp.js and portal/worker/src/programs/tools.js; copy them as they stand and fill in
their functions. The form is the Model Context Protocol, https://modelcontextprotocol.io/specification/2026-07-28,
which older assistants still begin with "initialize". docs/published-programs.md comes finished from the architect.
*/
import { existsSync, readFileSync } from 'node:fs';
import { Cases, clock, line, load, row, World } from '../programs.mjs';

const PROVES = [
  'portal/app/functions/api/programs/mcp.js',
  'portal/worker/src/programs/tools.js',
  'docs/published-programs.md',
];
const ROOT = new URL('../../../../', import.meta.url);
const NOW = '2026-12-27T12:00:00Z';
const RATE = 'gus:unemployment_rate';
const TABLE = 'gold.fact_labour_monthly';
const NEW = '2026-07-28';
const OLD = '2025-11-25';
const VERSION = 'io.modelcontextprotocol/protocolVersion';
const LINES = [
  line('unemployment_rate', { name_en: 'Unemployment rate', name_pl: 'Stopa bezrobocia' }),
  line('employment_rate', { name_en: 'Employment rate', name_pl: 'Wskaźnik zatrudnienia' }),
  line('vacancies', { name_en: 'Vacancies', unit: 'jobs', keys: { v: { publisher: 'GUS', unit: 'jobs', checked: '2026-12-23' } }, ways: ['sum'] }),
];
const ROWS = {
  [TABLE]: [
    row(RATE, 'PL', '2026-10-01', 5.6),
    row(RATE, 'PL', '2026-11-01', 5, { status: 'provisional' }),
    row(RATE, 'PL', '2026-12-01', null, { status: 'confidential' }),
    row('v', 'PL', '2026-11-01', 90_000),
  ],
};
const world = (more) => new World({ lines: LINES, rows: ROWS, ...more });

/** One message; the version stands where the newest form wants it, or not at all for the older form. */
function sent(method, params = {}, { version = NEW, header = version, id = 1, headers = {} } = {}) {
  const meta = version === NEW || header !== version ? { _meta: { [VERSION]: version, 'io.modelcontextprotocol/clientCapabilities': {} } } : {};
  return {
    method: 'POST',
    headers: {
      'content-type': 'application/json',
      accept: 'application/json, text/event-stream',
      ...(header ? { 'mcp-protocol-version': header, 'mcp-method': method } : {}),
      ...headers,
    },
    body: JSON.stringify({ jsonrpc: '2.0', ...(id === null ? {} : { id }), method, params: { ...params, ...meta } }),
  };
}

const tell = async (method, params, more, here = world()) => here.json('/api/programs/mcp', sent(method, params, more));
const use = async (name, given, here) => (await tell('tools/call', { name, arguments: given }, {}, here)).result;
const text = async (name, given, here) => (await use(name, given, here)).content.map((part) => part.text).join('\n');

/** The names of the tools, when each has a plain description and names its inputs. */
async function list(more) {
  const { result } = await tell('tools/list', {}, more);
  const poor = result.tools.filter(({ title, description, inputSchema }) => {
    const inputs = Object.values(inputSchema.properties);
    const told = inputs.length && inputs.every((input) => input.type && input.description);
    return !title || !/^[A-Z].{30,300}\.$/s.test(description) || inputSchema.type !== 'object' || inputSchema.additionalProperties !== false || !told;
  });
  return result.tools.map(({ name }) => name).join(', ') + (poor.length ? `; poor: ${poor.map(({ name }) => name).join(', ')}` : '');
}

const inputs = async () => {
  const { result } = await tell('tools/list');
  return result.tools.map(({ inputSchema }) => [Object.keys(inputSchema.properties).join(' '), (inputSchema.required ?? []).join(' ')]);
};

/** An assistant that finds the measure, looks at it and asks for the value, as it would for the question. */
async function november() {
  const here = world();
  const [first] = (await use('search', { q: 'unemployment' }, here)).structuredContent.measures;
  const told = JSON.parse(await text('describe', { measure: first.id }, here));
  const answer = await text('get_values', { measure: told.id, area: 'PL', period: '2026-11' }, here);
  return answer.replace('2026-11 PL: ', '');
}

/** The status of an answer without a body that can be read, or its error. */
async function status(given, here = world()) {
  const answer = await here.ask('/api/programs/mcp', given);
  const body = await answer.text();
  return body ? [answer.status, JSON.parse(body).error?.code ?? null] : [answer.status];
}

const raw = (body) => ({ ...sent('tools/list'), body });

/** The same key and the same limits as for the other addresses. */
async function limits() {
  const here = world({ bytes: 9_000_000_000 });
  const ask = { measure: 'unemployment_rate', area: 'PL', period: '2026-11' };
  await use('get_values', ask, here);
  const { isError, content } = await use('get_values', ask, here);
  return [isError, content[0].text, here.questions.length];
}

/** What docs/published-programs.md says. */
function document() {
  const path = new URL('docs/published-programs.md', ROOT);
  if (!existsSync(path)) return 'no document';
  const held = readFileSync(path, 'utf8');
  const parts = [
    ['key', /^## Get a key$/m.test(held) && held.includes('CF-Access-Client-Id') && held.includes('CF-Access-Client-Secret')],
    ['withdrawal', /^## Withdraw a key$/m.test(held)],
  ];
  const calls = ['search', 'describe', 'values'].filter((action) => held.includes(`/api/programs/${action}?`));
  const tools = ['search', 'describe', 'get_values'].filter((name) => held.includes(`\`${name}\``));
  const examples = tools.length === 3 ? calls.length : 0;
  return [...parts.filter(([, told]) => told).map(([name]) => name), `${examples} examples`].join(', ');
}

clock(NOW);
const cases = new Cases();
const [one, two, three] = [1, 2, 3].map((number) => `S-PUBL-013-${number}`);

await cases.same(one, 'list of tools', list, 'search, describe, get_values');
await cases.same(one, 'list of tools, older form', () => list({ version: OLD }), 'search, describe, get_values');
await cases.same(one, 'inputs', inputs, [['q', 'q'], ['measure', 'measure'], ['measure area period total skip', 'measure area period']]);
await cases.same(one, 'how long the list may be kept', async () => {
  const { resultType, ttlMs, cacheScope } = (await tell('tools/list')).result;
  return [resultType, ttlMs, cacheScope];
}, ['complete', 3_600_000, 'private']);
await cases.same(one, 'what the server can do', async () => {
  const { resultType, supportedVersions, capabilities, instructions } = (await tell('server/discover')).result;
  return [resultType, supportedVersions, capabilities, typeof instructions];
}, ['complete', [NEW, OLD, '2025-06-18', '2025-03-26'], { tools: {} }, 'string']);
await cases.same(one, 'the older greeting', async () => {
  const { jsonrpc, id, result } = await tell('initialize', { protocolVersion: '2025-06-18', capabilities: {} }, { version: '', id: 'a' });
  return [jsonrpc, id, result];
}, ['2.0', 'a', { protocolVersion: '2025-06-18', capabilities: { tools: {} }, serverInfo: { name: 'zohelo-data', version: '1' } }]);
await cases.same(one, 'a greeting of an unknown version', async () =>
  (await tell('initialize', { protocolVersion: '2024-01-01' }, { version: '' })).result.protocolVersion, OLD);
await cases.same(one, 'after the greeting', () => status(sent('notifications/initialized', {}, { version: OLD, id: null })), [202]);
await cases.same(one, 'ping', async () => (await tell('ping', {}, { version: OLD })).result, {});
await cases.same(one, 'no key', () => status({ ...sent('tools/list'), signed: '' }).catch(({ name }) => name), 'SyntaxError');
await cases.same(one, 'a version that nobody knows', async () => {
  const { status: number, error } = await tell('tools/list', {}, { version: '1900-01-01', header: '1900-01-01' });
  return [number, error.code, error.data.requested, error.data.supported.length];
}, [400, -32022, '1900-01-01', 4]);
await cases.same(one, 'two versions in one message', () => status(sent('tools/list', {}, { version: NEW, header: OLD })), [400, -32020]);
await cases.same(one, 'an unknown method', () => status(sent('resources/list')), [404, -32601]);
await cases.same(one, 'no JSON', () => status(raw('{')), [400, -32700]);
await cases.same(one, 'no message', () => status(raw('[]')), [400, -32600]);
await cases.same(one, 'GET', async () => (await status({ method: 'GET' }))[0], 405);
await cases.same(one, 'DELETE', async () => (await status({ method: 'DELETE' }))[0], 405);
await cases.same(one, 'a page of somebody else', async () => (await status(sent('tools/list', {}, { headers: { origin: 'https://evil.example' } })))[0], 403);
await cases.same(one, 'the own page', async () => (await status(sent('tools/list', {}, { headers: { origin: 'https://data.example.com' } })))[0], 200);
await cases.same(two, '1 question', november, '5.0 percent, provisional, GUS, 2026-12-23');
await cases.same(two, 'several values', () => text('get_values', { measure: 'unemployment_rate', area: 'PL', period: '2026' }), [
  '2026-10 PL: 5.6 percent, ok, GUS, 2026-12-23',
  '2026-11 PL: 5.0 percent, provisional, GUS, 2026-12-23',
  '2026-12 PL: no value, confidential, GUS, 2026-12-23',
].join('\n'));
await cases.same(two, 'another unit', () => text('get_values', { measure: 'vacancies', area: 'PL', period: '2026' }), '2026-11 PL: 90000 jobs, ok, GUS, 2026-12-23');
await cases.same(two, 'the values for a program', async () => {
  const { structuredContent, isError, resultType } = await use('get_values', { measure: 'unemployment_rate', area: 'PL', period: '2026-11' });
  return [structuredContent.values.length, structuredContent.measure, isError, resultType];
}, [1, 'unemployment_rate', false, 'complete']);
await cases.same(two, 'more than one part', more, '10000 lines, then 10,001 in all, go on with skip 10000');
await cases.same(two, 'a total', async () => (await use('get_values', { measure: 'vacancies', area: 'PL', period: '2026', total: 'sum' })).structuredContent.totals[0].value, 90_000);
await cases.same(two, 'a total in words', () => text('get_values', { measure: 'vacancies', area: 'PL,DE', period: '2026', total: 'sum' }), '2026-11: no value, no total: 50 percent missing, GUS, 2026-12-23');
await cases.same(two, 'a wrong name', async () => {
  const { isError, content } = await use('describe', { measure: 'unemploymnt_rate' });
  return [isError, content[0].text];
}, [true, 'There is no measure with this name.\nNearest names: unemployment_rate, employment_rate, vacancies']);
await cases.same(two, 'a rate added up', async () => {
  const { isError, content } = await use('get_values', { measure: 'unemployment_rate', area: 'PL', period: '2026', total: 'sum' });
  return [isError, content[0].text];
}, [true, 'A rate cannot be added up.']);
await cases.same(two, 'an unknown tool', () => status(sent('tools/call', { name: 'sql', arguments: { q: 'SELECT 1' } })), [200, -32602]);
await cases.same(two, 'after 9 GB', limits, [true, '9 GB were read this month. Questions are answered again from 2027-01-01.', 1]);
await cases.same(three, 'document', async () => document(), 'key, withdrawal, 3 examples');
await cases.same(three, 'the tools of the document', async () => {
  const held = readFileSync(new URL('docs/published-programs.md', ROOT), 'utf8');
  const { TOOLS } = await load('portal/worker/src/programs/tools.js');
  return TOOLS.filter(({ name }) => !held.includes(`\`${name}\``)).length;
}, 0);
cases.end();

/** An answer of two parts: its lines and the last of them. */
async function more() {
  const start = Date.UTC(1990, 0, 1);
  const days = Array.from({ length: 10_001 }, (_, place) => row(RATE, 'PL', new Date(start + place * 86_400_000).toISOString().slice(0, 10), 5, { frequency: 'D' }));
  const here = world({ rows: { [TABLE]: days } });
  const lines = (await text('get_values', { measure: 'unemployment_rate', area: 'PL', period: '1990..2026' }, here)).split('\n');
  return `${lines.length - 1} lines, then ${lines.at(-1)}`;
}
