/*
Scenario check of PUBL-013: the way in for AI assistants.

Written by the architect before the code. The names and the words of the answers stand in .assembly/agreed/:
portal/app/functions/api/programs/mcp.js and portal/worker/src/programs/tools.js; copy them as they stand and fill in
their functions. The form is the Model Context Protocol, https://modelcontextprotocol.io/specification/2026-07-28,
which older assistants still begin with "initialize". docs/published-programs.md comes finished from the architect.
*/
import { Cases } from '../programs.mjs';
import { NEW, OLD, inputs, list, raw, sent, status, tell } from '../worlds/programs_assistant.mjs';

const PROVES = ["portal/app/functions/api/programs/mcp.js", "portal/worker/src/programs/tools.js", "docs/published-programs.md"];

const cases = new Cases();
const one = "S-PUBL-013-1";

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
cases.end();
