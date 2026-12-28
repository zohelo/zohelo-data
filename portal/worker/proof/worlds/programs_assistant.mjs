/*
What the checks of PUBL-013 and its other parts build: the given data and how a page is read.

Written by the architect before the code; it holds no case itself.
*/

import { existsSync, readFileSync } from 'node:fs';
import { clock, line, row, World } from '../programs.mjs';
export const ROOT = new URL('../../../../', import.meta.url);
export const NOW = '2026-12-27T12:00:00Z';
export const RATE = 'gus:unemployment_rate';
export const TABLE = 'gold.fact_labour_monthly';
export const NEW = '2026-07-28';
export const OLD = '2025-11-25';
export const VERSION = 'io.modelcontextprotocol/protocolVersion';
export const LINES = [
  line('unemployment_rate', { name_en: 'Unemployment rate', name_pl: 'Stopa bezrobocia' }),
  line('employment_rate', { name_en: 'Employment rate', name_pl: 'Wskaźnik zatrudnienia' }),
  line('vacancies', { name_en: 'Vacancies', unit: 'jobs', keys: { v: { publisher: 'GUS', unit: 'jobs', checked: '2026-12-23' } }, ways: ['sum'] }),
];
export const ROWS = {
  [TABLE]: [
    row(RATE, 'PL', '2026-10-01', 5.6),
    row(RATE, 'PL', '2026-11-01', 5, { status: 'provisional' }),
    row(RATE, 'PL', '2026-12-01', null, { status: 'confidential' }),
    row('v', 'PL', '2026-11-01', 90_000),
  ],
};
export const world = (more) => new World({ lines: LINES, rows: ROWS, ...more });

/** One message; the version stands where the newest form wants it, or not at all for the older form. */
export function sent(method, params = {}, { version = NEW, header = version, id = 1, headers = {} } = {}) {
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

export const tell = async (method, params, more, here = world()) => here.json('/api/programs/mcp', sent(method, params, more));
export const use = async (name, given, here) => (await tell('tools/call', { name, arguments: given }, {}, here)).result;
export const text = async (name, given, here) => (await use(name, given, here)).content.map((part) => part.text).join('\n');

/** The names of the tools, when each has a plain description and names its inputs. */
export async function list(more) {
  const { result } = await tell('tools/list', {}, more);
  const poor = result.tools.filter(({ title, description, inputSchema }) => {
    const inputs = Object.values(inputSchema.properties);
    const told = inputs.length && inputs.every((input) => input.type && input.description);
    return !title || !/^[A-Z].{30,300}\.$/s.test(description) || inputSchema.type !== 'object' || inputSchema.additionalProperties !== false || !told;
  });
  return result.tools.map(({ name }) => name).join(', ') + (poor.length ? `; poor: ${poor.map(({ name }) => name).join(', ')}` : '');
}

export const inputs = async () => {
  const { result } = await tell('tools/list');
  return result.tools.map(({ inputSchema }) => [Object.keys(inputSchema.properties).join(' '), (inputSchema.required ?? []).join(' ')]);
};

/** An assistant that finds the measure, looks at it and asks for the value, as it would for the question. */
export async function november() {
  const here = world();
  const [first] = (await use('search', { q: 'unemployment' }, here)).structuredContent.measures;
  const told = JSON.parse(await text('describe', { measure: first.id }, here));
  const answer = await text('get_values', { measure: told.id, area: 'PL', period: '2026-11' }, here);
  return answer.replace('2026-11 PL: ', '');
}

/** The status of an answer without a body that can be read, or its error. */
export async function status(given, here = world()) {
  const answer = await here.ask('/api/programs/mcp', given);
  const body = await answer.text();
  return body ? [answer.status, JSON.parse(body).error?.code ?? null] : [answer.status];
}

export const raw = (body) => ({ ...sent('tools/list'), body });

/** The same key and the same limits as for the other addresses. */
export async function limits() {
  const here = world({ bytes: 9_000_000_000 });
  const ask = { measure: 'unemployment_rate', area: 'PL', period: '2026-11' };
  await use('get_values', ask, here);
  const { isError, content } = await use('get_values', ask, here);
  return [isError, content[0].text, here.questions.length];
}

/** What docs/published-programs.md says. */
export function document() {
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

/** An answer of two parts: its lines and the last of them. */
export async function more() {
  const start = Date.UTC(1990, 0, 1);
  const days = Array.from({ length: 10_001 }, (_, place) => row(RATE, 'PL', new Date(start + place * 86_400_000).toISOString().slice(0, 10), 5, { frequency: 'D' }));
  const here = world({ rows: { [TABLE]: days } });
  const lines = (await text('get_values', { measure: 'unemployment_rate', area: 'PL', period: '1990..2026' }, here)).split('\n');
  return `${lines.length - 1} lines, then ${lines.at(-1)}`;
}
