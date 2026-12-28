/*
Scenario check of ACCESS-022: the door tells the counter what was read.

Written by the architect before the code. portal/worker/src/access/after.js holds the agreed names register, readerOf
and tell. The door (portal/app/functions/_middleware.js) calls tell(context) once for each allowed request, for a
refused one never. A registered function gets the path without what follows "?", the kind of reader and context.env.
It never gets the pass or the account. The answer of the page goes out as it is, also while a function still works.
*/
import { webcrypto } from 'node:crypto';

const PROVES = ["portal/app/functions/_middleware.js", "portal/worker/src/access/after.js"];

const ROOT = new URL('../../../../', import.meta.url);
const TEAM = 'team.example.cloudflareaccess.com';
const ENV = { ACCESS_TEAM_DOMAIN: TEAM, ACCESS_APP_AUD: 'application-a', PORTAL_SIGNIN_ALLOWED_EMAILS: 'owner@example.com' };
const RSA = { name: 'RSASSA-PKCS1-v1_5', modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]), hash: 'SHA-256' };

const pair = await webcrypto.subtle.generateKey(RSA, true, ['sign', 'verify']);
const jwk = { ...(await webcrypto.subtle.exportKey('jwk', pair.publicKey)), kid: 'key-1' };
const base64 = (value) => Buffer.from(value).toString('base64url');
globalThis.fetch = async () => Response.json({ keys: [jwk] });

async function pass(email = 'owner@example.com') {
  const claims = { iss: `https://${TEAM}`, aud: ['application-a'], exp: Math.floor(Date.now() / 1000) + 600, email };
  const text = `${base64(JSON.stringify({ alg: 'RS256', kid: 'key-1' }))}.${base64(JSON.stringify(claims))}`;
  const signature = await webcrypto.subtle.sign('RSASSA-PKCS1-v1_5', pair.privateKey, new TextEncoder().encode(text));
  return `${text}.${base64(new Uint8Array(signature))}`;
}

const seen = [];
let work = () => undefined;
const count = (...given) => {
  seen.push(given);
  return work();
};
let loose = 0;
process.on('unhandledRejection', () => {
  loose += 1;
});

/** One request through the door: the answer, and how many pieces of work were handed over. */
async function ask(address, { headers = {}, signed = pass(), counter = () => undefined } = {}) {
  seen.length = 0;
  work = counter;
  const { register } = await import(new URL('portal/worker/src/access/after.js', ROOT).href);
  const { onRequest } = await import(new URL('portal/app/functions/_middleware.js', ROOT).href);
  register(count);
  register(count);
  const handed = [];
  const given = await signed;
  const request = new Request(`https://data.example.com${address}`, {
    headers: { ...(given ? { 'cf-access-jwt-assertion': given } : {}), ...headers },
  });
  const next = async () => new Response('the page', { headers: { etag: 'e1' } });
  const late = new Promise((end) => setTimeout(() => end('the answer waits for the counter'), 1000).unref());
  const answer = await Promise.race([onRequest({ request, env: ENV, next, waitUntil: (piece) => handed.push(piece) }), late]);
  if (typeof answer === 'string') return { answer };
  await new Promise((end) => setTimeout(end, 5));
  const same = answer.headers.get('etag') === 'e1' && (await answer.text()) === 'the page';
  return { answer: same ? `${answer.status} as before` : String(answer.status), handed: handed.length };
}

const refused = async (signed) => {
  const { answer } = await ask('/api/published/x', { signed });
  return `${answer} => ${seen.length} calls`;
};

const three = 'S-ACCESS-022-3';
const cases = [
  [`${three} no pass`, () => refused(''), '401 => 0 calls'],
  [`${three} an account that is not on the list`, () => refused(pass('someone@example.com')), '403 => 0 calls'],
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
