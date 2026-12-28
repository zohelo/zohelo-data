/*
Scenario check of PUBL-040: the way in for AI assistants.

Written by the architect before the code. The names and the words of the answers stand in .assembly/agreed/:
portal/app/functions/api/programs/mcp.js and portal/worker/src/programs/tools.js; copy them as they stand and fill in
their functions. The form is the Model Context Protocol, https://modelcontextprotocol.io/specification/2026-07-28,
which older assistants still begin with "initialize". docs/published-programs.md comes finished from the architect.
*/
import { readFileSync } from 'node:fs';
import { Cases, load } from '../programs.mjs';
import { ROOT, document, limits, more, november, sent, status, text, use } from '../worlds/programs_assistant.mjs';

const PROVES = ["portal/app/functions/api/programs/mcp.js", "portal/worker/src/programs/tools.js", "docs/published-programs.md"];

const cases = new Cases();
const two = "S-PUBL-040-2";
const three = "S-PUBL-040-3";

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
