/*
Scenario check of EXPL-023: the browser reads values of Gold directly.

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

import { Cases } from "../browser.mjs";
import { AGES, AREAS, YEARS, first, measured, verdict } from '../worlds/explorer_speed.mjs';

const PROVES = ["portal/app/src/explorer/values/read.ts", "portal/app/src/explorer/values/links.ts", "portal/app/functions/api/explorer/links.js"];

const cases = new Cases();

await cases.same("S-EXPL-023-1", "10,000 cells, loaded 100 times => 95th: 3 s or less", async () => {
  const { out, cells } = await measured(Array.from({ length: 100 }, (_, n) => ({ areas: AREAS.slice(n * 15, n * 15 + 500), periods: YEARS })));
  return cells === 10_000 ? verdict(out, 3) : `${cells} cells`;
}, "95th: 3 s or less");
// 10 times here: 100 times would take longer than a check may take.
await cases.same("S-EXPL-023-2", "400,000 cells, loaded 10 times => 95th: 15 s or less", async () => {
  const { out, cells } = await measured(Array(10).fill({ areas: AREAS, periods: YEARS, breakdowns: { age: AGES } }));
  return cells === 400_000 ? verdict(out, 15) : `${cells} cells`;
}, "95th: 15 s or less");
await cases.same("S-EXPL-023-3", "95th: 6 s => issue goes back with the numbers", async () => (await first()) && verdict([...Array(94).fill(1), ...Array(6).fill(6)], 3), "95th: 6.0 s, at most 3 s: the issue goes back with the numbers");
await cases.end();
