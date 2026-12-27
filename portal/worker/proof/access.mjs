/*
Scenario check of ACCESS-001: one door stands before every address of the portal, files of the pages included.

Written by the architect before the code. It uses the door only from outside:

  portal/app/functions/_middleware.js   export const onRequest = (context) => Promise<Response>
      context.request, context.env and context.next() are those of Cloudflare Pages. A refused request never reaches next().
  portal/worker/src/access/pass.js      the rules of the pass, used by the door
  portal/cloudflare_setup.py            gives the pages the variable ACCESS_APP_AUD: the "aud" of the Access app of the portal

A pass is the token of Cloudflare Access: header cf-access-jwt-assertion, or else cookie CF_Authorization. It is valid when
its algorithm is RS256, a key of https://<ACCESS_TEAM_DOMAIN>/cdn-cgi/access/certs signed it, iss is
https://<ACCESS_TEAM_DOMAIN>, the list aud holds ACCESS_APP_AUD, and exp (seconds) is in the future.
Its email must stand in PORTAL_SIGNIN_ALLOWED_EMAILS (divided by commas; small and capital letters are the same).

  no valid pass, or anything missing or unreadable   401 Please sign in.
  a valid pass of an account that is not on the list 403 You have no access with this account.

The answer is plain text. Nothing else about the pass is told.
*/
import { spawnSync } from 'node:child_process';
import { webcrypto } from 'node:crypto';
import { existsSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

const PROVES = ['portal/app/functions/*', 'portal/worker/src/access/*', 'portal/cloudflare_setup.py'];

const ROOT = new URL('../../../', import.meta.url);
const TEAM = 'team.example.cloudflareaccess.com';
const ENV = { ACCESS_TEAM_DOMAIN: TEAM, ACCESS_APP_AUD: 'application-a', PORTAL_SIGNIN_ALLOWED_EMAILS: 'owner@example.com, second@example.com' };
const SIGN_IN = '401 "Please sign in."';
const NO_ACCESS = '403 "You have no access with this account."';
const RSA = { name: 'RSASSA-PKCS1-v1_5', modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]), hash: 'SHA-256' };

const pair = await webcrypto.subtle.generateKey(RSA, true, ['sign', 'verify']);
const stranger = await webcrypto.subtle.generateKey(RSA, true, ['sign', 'verify']);
const jwk = { ...(await webcrypto.subtle.exportKey('jwk', pair.publicKey)), kid: 'key-1' };
const base64 = (value) => Buffer.from(value).toString('base64url');

async function pass(change = {}, head = {}, key = pair.privateKey) {
  const now = Math.floor(Date.now() / 1000);
  const claims = { iss: `https://${TEAM}`, aud: ['application-a'], exp: now + 600, iat: now - 60, email: 'owner@example.com', ...change };
  const text = `${base64(JSON.stringify({ alg: 'RS256', kid: 'key-1', ...head }))}.${base64(JSON.stringify(claims))}`;
  const signature = await webcrypto.subtle.sign('RSASSA-PKCS1-v1_5', key, new TextEncoder().encode(text));
  return `${text}.${base64(new Uint8Array(signature))}`;
}

/** What the door answers: the number and the text; "door missing" as long as there is none. */
async function ask(address, headers = {}, env = ENV, method = 'GET') {
  const door = new URL('portal/app/functions/_middleware.js', ROOT);
  if (!existsSync(door)) return 'door missing';
  let reached = false;
  const next = async () => {
    reached = true;
    return new Response('the page');
  };
  try {
    const { onRequest } = await import(door.href);
    const request = new Request(`https://data.example.com${address}`, { method, headers });
    const answer = await onRequest({ request, env, next, params: {}, data: {}, waitUntil() {} });
    const text = `${answer.status} "${await answer.text()}"`;
    return reached && answer.status !== 200 ? `${text}, but the page was reached` : text;
  } catch (error) {
    return `the door broke: ${error.message}`;
  }
}

globalThis.fetch = async (address) =>
  String(address?.url ?? address) === `https://${TEAM}/cdn-cgi/access/certs` ? Response.json({ keys: [jwk] }) : new Response('', { status: 404 });

/** The audience that the setup gives to the pages, found with a pretend Cloudflare. */
function givenAudience() {
  const code = `
import json, os, runpy, sys, types
sent = []
class Answer:
    status_code = 200
    def __init__(self, result): self.result = result
    def json(self): return {"success": True, "result": self.result}
def request(method, url, json=None, **_):
    if "/pages/projects/" in url and method == "PATCH": sent.append(json)
    app = {"id": "app-1", "name": "zohelo-data-portal", "aud": "application-a"}
    other = {"id": "app-2", "name": "another", "aud": "application-b"}
    if "/access/organizations" in url: return Answer({"auth_domain": "${TEAM}"})
    if "/access/apps" in url: return Answer([other, app] if method == "GET" and url.endswith("/access/apps") else app)
    if "/identity_providers" in url: return Answer([{"id": "idp-1", "type": "onetimepin"}])
    if "/access/policies" in url and method == "GET": return Answer([])
    return Answer({"id": "made-1", "name": "made"})
sys.modules["requests"] = types.SimpleNamespace(request=request)
sys.argv = ["cloudflare_setup.py"]
runpy.run_path("portal/cloudflare_setup.py", run_name="__main__")
names = [set_["env_vars"].get("ACCESS_APP_AUD", {}).get("value") for body in sent for set_ in body["deployment_configs"].values() if "env_vars" in set_]
print("audience", names[-1] if names and len(set(names[-2:])) == 1 else None)
`;
  const names = ['CLOUDFLARE_API_TOKEN', 'CLOUDFLARE_ACCOUNT_ID', 'STORAGE_LANDING_BUCKET_NAME', 'STORAGE_LAKEHOUSE_BUCKET_NAME'];
  const env = { PATH: process.env.PATH, HOME: process.env.HOME, PORTAL_SIGNIN_ALLOWED_EMAILS: 'owner@example.com', ...Object.fromEntries(names.map((n) => [n, 'x'])) };
  const done = spawnSync('python3', ['-c', code], { cwd: fileURLToPath(ROOT), env, encoding: 'utf8', timeout: 60000 });
  return /^audience (.*)$/m.exec(done.stdout)?.[1] ?? `the setup broke: ${(done.stderr || done.stdout).trim().split('\n').at(-1)}`;
}

const token = (value) => ({ 'cf-access-jwt-assertion': value });
const seconds = (n) => Math.floor(Date.now() / 1000) + n;
const claimed = { 'cf-access-authenticated-user-email': 'owner@example.com' };
const [unsigned] = [await pass({}, { alg: 'none' })].map((t) => `${t.split('.').slice(0, 2).join('.')}.`);

const cases = [
  ['S-ACCESS-001-1 GET /api/files without a pass', await ask('/api/files'), SIGN_IN],
  ['S-ACCESS-001-1 the first page without a pass', await ask('/'), SIGN_IN],
  ['S-ACCESS-001-1 a file of the pages without a pass', await ask('/assets/index.js'), SIGN_IN],
  ['S-ACCESS-001-1 another method without a pass', await ask('/api/files', {}, ENV, 'OPTIONS'), SIGN_IN],
  ['S-ACCESS-001-1 a pass that is no pass', await ask('/', token('abc')), SIGN_IN],
  ['S-ACCESS-001-2 a pass for application B', await ask('/', token(await pass({ aud: ['application-b'] }))), SIGN_IN],
  ['S-ACCESS-001-2 a pass that names no application', await ask('/', token(await pass({ aud: undefined }))), SIGN_IN],
  ['S-ACCESS-001-2 a pass of another issuer', await ask('/', token(await pass({ iss: 'https://other.example.com' }))), SIGN_IN],
  ['S-ACCESS-001-2 a pass that names no issuer', await ask('/', token(await pass({ iss: undefined }))), SIGN_IN],
  ['S-ACCESS-001-2 the application of the portal is not known', await ask('/', token(await pass()), { ...ENV, ACCESS_APP_AUD: undefined }), SIGN_IN],
  ['S-ACCESS-001-2 the setup tells the pages their application', givenAudience(), 'application-a'],
  ['S-ACCESS-001-3 a pass that ended one minute ago', await ask('/', token(await pass({ exp: seconds(-60) }))), SIGN_IN],
  ['S-ACCESS-001-3 a pass without an end', await ask('/', token(await pass({ exp: undefined }))), SIGN_IN],
  ['S-ACCESS-001-4 someone@example.com', await ask('/', token(await pass({ email: 'someone@example.com' }))), NO_ACCESS],
  ['S-ACCESS-001-4 a pass without an account', await ask('/', token(await pass({ email: undefined }))), SIGN_IN],
  ['S-ACCESS-001-4 nobody is on the list', await ask('/', token(await pass()), { ...ENV, PORTAL_SIGNIN_ALLOWED_EMAILS: '' }), NO_ACCESS],
  ['S-ACCESS-001-5 the account of the owner', await ask('/api/files', token(await pass())), '200 "the page"'],
  ['S-ACCESS-001-5 the pass in the cookie', await ask('/', { cookie: `a=b; CF_Authorization=${await pass({ email: 'Second@example.com' })}` }), '200 "the page"'],
  ['S-ACCESS-001-6 a header with a name, no pass', await ask('/', claimed), SIGN_IN],
  ['S-ACCESS-001-6 a header with a name and a pass nobody signed', await ask('/', { ...claimed, ...token(unsigned) }), SIGN_IN],
  ['S-ACCESS-001-6 a header with a name and a pass of another algorithm', await ask('/', { ...claimed, ...token(await pass({}, { alg: 'HS256' })) }), SIGN_IN],
  ['S-ACCESS-001-6 a header with a name and a pass a stranger signed', await ask('/', { ...claimed, ...token(await pass({}, {}, stranger.privateKey)) }), SIGN_IN],
];

let failed = 0;
for (const [name, found, expected] of cases) {
  const right = found === expected;
  if (!right) failed += 1;
  console.log(`${right ? 'ok' : 'FAILED'} ${name}`);
  if (!right) console.log(`  expected ${expected}, found ${found}`);
}
console.log(`${cases.length} cases, ${failed} failed`);
process.exitCode = failed ? 1 : 0;
