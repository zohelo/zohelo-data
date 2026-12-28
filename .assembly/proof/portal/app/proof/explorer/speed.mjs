/*
Scenario check of EXPL-003: the browser reads values of Gold directly.

Written by the architect before the code. The parts:

  functions/api/explorer/links.js   onRequestGet({ request, env }), behind the door of the portal:
      ?measure=<id>     the file 06_published/portal/v1/blocks/<block>.json of env.LAKEHOUSE as it is (names in
                        .assembly/agreed/portal/app/src/explorer/measure/load.ts), and in each of its files also
                        "url": "/api/explorer/links?file=<key>". <block> is the id when it has only letters a to z and A to Z,
                        digits, "_", "-", "." and ":", else the first 16 signs of the sha256 of the id. No such block: 404.
      ?file=<key>       the data file. Only a key that begins with "04_gold/", ends with ".parquet" and has no "..": else 404. One
                        range ("bytes=0-99", "bytes=100-", "bytes=-100") gives 206 with content-range; accept-ranges and
                        content-length always. HEAD works too: export const onRequest for both.
                        "cache-control: private, max-age=31536000, immutable", because a file of Gold is never written again.
      The storage does not answer: 503.
  src/explorer/values/links.ts      asks for the links of a measure, once per visit.
  src/explorer/values/read.ts       readValues() of .assembly/agreed/portal/app/src/explorer/values/read.ts. It starts one engine of its own
      with initializeWasmConnection() when it is first asked, and keeps it. One Value for every row that is there; a combination
      without a row is left out. Read are the rows with measure_key in Block.keys (value times the number there), geography_key in
      areas, date_key of the periods, breakdown_sk whose combination fits.
      period        from date_key by frequency: A "2024", S "2024-S1", Q "2024-Q3", M "2024-11", W, D and H "2024-11-05"
      breakdowns    a breakdown that is left out means its total; without a total every member of it
      code          from observation_status_key: P "provisional", E "estimated", C "secret", O "missing", M "not applicable", else "";
                    value null has at least "missing"
      onProgress    the share of the bytes, 1 at the end
      A file that cannot be read: the promise breaks with Error("HTTP 503").

The measurement runs on a line of 50 Mbit/s with a made-up file in the form of the facts: 400,000 rows, 2,000 areas, 20 years, 10 members of a
breakdown, several MB. The engine has been started before; it is a part of the portal. When a time is missed the case prints it, and the
issue goes back to the architect with these numbers.
*/

import { ask, Cases } from "../browser.mjs";
import { AREAS, NEW, OLD, YEARS, files, first, lake, read } from '../worlds/explorer_speed.mjs';

const PROVES = ["portal/app/functions/api/explorer/links.js", "portal/app/src/explorer/values/read.ts", "portal/app/src/explorer/values/links.ts"];

const cases = new Cases();

await cases.same("S-EXPL-003-4", "replaced 1 minute ago => complete", async () => {
  await first();
  const before = await (await ask("/api/explorer/links?measure=gus:B1:persons", { files: lake(OLD) })).json();
  const values = await read({ areas: AREAS.slice(0, 50), periods: YEARS });
  const after = await (await ask("/api/explorer/links?measure=gus:B1:persons", { files: lake(NEW) })).json();
  return values.length === 1000 && before.files[0].key === OLD && after.files[0].key === NEW ? "complete" : `${values.length} values`;
}, "complete");
await cases.same("S-EXPL-003-4", "parts of a file, and what is no data file", async () => {
  const got = async (path, range) => {
    const answer = await ask(`/api/explorer/links?${path}`, { files: lake() }, { headers: range ? { range } : {} });
    return [answer.status, answer.status < 300 ? (await answer.arrayBuffer()).byteLength : 0];
  };
  const size = files()[OLD].length;
  return [await got(`file=${OLD}`), await got(`file=${OLD}`, "bytes=0-99"), await got(`file=${OLD}`, `bytes=${size - 8}-`), await got(`file=${OLD}`, "bytes=-8"), await got("file=_control/health.json"), await got("file=04_gold/../_control/x.parquet"), await got("measure=none"), await got("file=04_gold/none.parquet")].map(([status, length]) => (length === size ? `${status} whole` : `${status} ${length}`));
}, ["200 whole", "206 100", "206 8", "206 8", "404 0", "404 0", "404 0", "404 0"]);
await cases.same("S-EXPL-003-5", "no pass => 401", async () => {
  const there = (await ask("/api/explorer/links?measure=gus:B1:persons", { files: lake() })).status;
  const { onRequest } = await import(new URL("../../functions/_middleware.js", import.meta.url).href);
  const env = { ACCESS_TEAM_DOMAIN: "team.example.cloudflareaccess.com", ACCESS_APP_AUD: "a", PORTAL_SIGNIN_ALLOWED_EMAILS: "owner@example.com" };
  const request = new Request(`https://data.example.com/api/explorer/links?file=${OLD}`);
  const refused = await onRequest({ request, env, next: async () => new Response("the file"), params: {}, data: {}, waitUntil() {} });
  return there === 200 ? `${refused.status}` : `the links answer ${there}`;
}, "401");
await cases.end();
