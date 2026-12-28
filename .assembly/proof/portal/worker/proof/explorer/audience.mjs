/*
Scenario check of EXPL-017, the part of the door: as long as warehouse/explorer/audience.yaml says "audience: owner", nobody
without an account gets a page, a list or a data file of the explorer.

Written by the architect before the code. There is nothing to change in the door; the coder only writes the setting.
The other scenarios are proven by ops/proof/explorer/audience.py.
*/
import { existsSync, readFileSync } from 'node:fs';

const PROVES = ["warehouse/explorer/audience.yaml", "portal/app/functions/_middleware.js"];

const ROOT = new URL('../../../../', import.meta.url);
const SETTING = new URL('warehouse/explorer/audience.yaml', ROOT);
const ENV = { ACCESS_TEAM_DOMAIN: 'team.example.cloudflareaccess.com', ACCESS_APP_AUD: 'a', PORTAL_SIGNIN_ALLOWED_EMAILS: 'owner@example.com' };
const ADDRESSES = ['/explorer', '/explorer/m/births', '/topics', '/api/measures', '/api/measures?block=births', '/api/explorer/links', '/api/topics'];

globalThis.fetch = async () => Response.json({ keys: [] });

/** The setting, then the status the door gives for an address without an account. */
async function refused(address) {
  if (!existsSync(SETTING)) return 'no setting';
  const said = /^audience: *(\w+)/m.exec(readFileSync(SETTING, 'utf8'))?.[1];
  try {
    const { onRequest } = await import(new URL('portal/app/functions/_middleware.js', ROOT).href);
    const request = new Request(`https://data.example.com${address}`);
    const answer = await onRequest({ request, env: ENV, next: async () => new Response('the page'), params: {}, data: {}, waitUntil() {} });
    return `${said}: ${answer.status}`;
  } catch (error) {
    return `the door broke: ${error.message}`;
  }
}

let failed = 0;
for (const address of ADDRESSES) {
  const found = await refused(address);
  const right = found === 'owner: 401';
  if (!right) failed += 1;
  console.log(`${right ? 'ok' : 'FAILED'} S-EXPL-017-1 no account asks for ${address}${right ? '' : `, expected 401, found ${found}`}`);
}
console.log(`${ADDRESSES.length} cases, ${failed} failed`);
process.exitCode = failed ? 1 : 0;
