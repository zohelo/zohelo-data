/*
Scenario check of ACCESS-010, the door: it knows the keys of programs.

Written by the architect before the code. Cloudflare Access turns a key (a service token) into a pass without "email";
"common_name" holds its Client ID. verifyPass(request, env) of portal/worker/src/access/pass.js lets such a pass in when
its Client ID stands in PROGRAM_KEYS (a comma between) and the path begins with "/api/programs/". Otherwise it is
403 "You have no access with this account." A pass with neither of the two names is 401, as today, and nothing changes
for persons. The setup at Cloudflare is checked in ops/proof/access/setup.py.
*/
import { webcrypto } from 'node:crypto';

const PROVES = ["portal/worker/src/access/pass.js"];

const ROOT = new URL('../../../../', import.meta.url);
const TEAM = 'team.example.cloudflareaccess.com';
const PERSONS = { ACCESS_TEAM_DOMAIN: TEAM, ACCESS_APP_AUD: 'application-a', PORTAL_SIGNIN_ALLOWED_EMAILS: 'owner@example.com' };
const ENV = { ...PERSONS, PROGRAM_KEYS: 'one.access, two.access' };
const RSA = { name: 'RSASSA-PKCS1-v1_5', modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]), hash: 'SHA-256' };
const SEARCH = '/api/programs/search?q=a';

const pair = await webcrypto.subtle.generateKey(RSA, true, ['sign', 'verify']);
const jwk = { ...(await webcrypto.subtle.exportKey('jwk', pair.publicKey)), kid: 'key-1' };
const base64 = (value) => Buffer.from(value).toString('base64url');
globalThis.fetch = async () => Response.json({ keys: [jwk] });

/** What the door answers to a pass with these names. */
async function ask(names, address = SEARCH, { env = ENV, seconds = 600 } = {}) {
  const claims = { iss: `https://${TEAM}`, aud: ['application-a'], exp: Math.floor(Date.now() / 1000) + seconds, ...names };
  const text = `${base64(JSON.stringify({ alg: 'RS256', kid: 'key-1' }))}.${base64(JSON.stringify(claims))}`;
  const signature = await webcrypto.subtle.sign('RSASSA-PKCS1-v1_5', pair.privateKey, new TextEncoder().encode(text));
  const { onRequest } = await import(new URL('portal/app/functions/_middleware.js', ROOT).href);
  const request = new Request(`https://data.example.com${address}`, {
    headers: { 'cf-access-jwt-assertion': `${text}.${base64(new Uint8Array(signature))}` },
  });
  const answer = await onRequest({ request, env, next: async () => new Response('the page'), waitUntil: () => undefined });
  const words = await answer.text();
  if (answer.status === 403) return words === 'You have no access with this account.' ? '403' : `403 ${words}`;
  return String(answer.status);
}

const key = (name) => ({ sub: '', common_name: name });
const one = "S-ACCESS-010-1";
const two = "S-ACCESS-010-2";
const three = "S-ACCESS-010-3";
const cases = [
  [`${one} key on the list`, () => ask(key('one.access')), '200'],
  [`${one} the second key`, () => ask(key('two.access'), '/api/programs/mcp'), '200'],
  [`${one} an old pass of the key`, () => ask(key('one.access'), SEARCH, { seconds: -60 }), '401'],
  [`${two} /api/published/x`, () => ask(key('one.access'), '/api/published/x'), '403'],
  [`${two} the first page`, () => ask(key('one.access'), '/'), '403'],
  [`${two} an address that only looks like it`, () => ask(key('one.access'), '/api/programs/../published/x'), '403'],
  [`${two} the name of the folder alone`, () => ask(key('one.access'), '/api/programsx'), '403'],
  [`${two} the address in the question`, () => ask(key('one.access'), '/api/tables?a=/api/programs/'), '403'],
  [`${three} unknown key`, () => ask(key('three.access')), '403'],
  [`${three} a part of a key`, () => ask(key('one')), '403'],
  [`${three} no list`, () => ask(key('one.access'), SEARCH, { env: PERSONS }), '403'],
  [`${three} an empty name`, () => ask(key(''), SEARCH, { env: { ...PERSONS, PROGRAM_KEYS: ' , ' } }), '401'],
  [`${three} a person everywhere`, () => ask({ email: 'owner@example.com' }, '/api/published/x'), '200'],
  [`${three} another person`, () => ask({ email: 'one.access' }), '403'],
];

let failed = 0;
for (const [name, find, expected] of cases) {
  let found;
  try {
    found = await find();
  } catch (error) {
    found = `${error.name}: ${error.code ?? error.message}`;
  }
  if (found === expected) console.log(`ok ${name}`);
  else {
    failed += 1;
    console.log(`FAILED ${name}, expected ${expected}, found ${found}`);
  }
}
console.log(`${cases.length} cases, ${failed} failed`);
process.exit(failed ? 1 : 0);
