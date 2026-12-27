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
import { spawnSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { ask, Cases, once, portal, ROOT, APP } from "../browser.mjs";

const PROVES = ["portal/app/src/explorer/values/read.ts", "portal/app/src/explorer/values/links.ts", "portal/app/functions/api/explorer/links.js"];

const OLD = "04_gold/gus/fact_population_annual/B1/r1.aaaa.parquet";
const NEW = "04_gold/gus/fact_population_annual/B1/r2.bbbb.parquet";
const YEARS = Array.from({ length: 20 }, (_, n) => `${2006 + n}`);
const AREAS = Array.from({ length: 2000 }, (_, n) => `TERC:${String(n).padStart(4, "0")}`);
const AGES = Array.from({ length: 10 }, (_, n) => (n ? `A${n}` : "_T"));
/** breakdown_sk is larger than what a number of JavaScript holds exactly. */
const key = (n) => String(9007199254740993n + BigInt(n));

/** The file: the value of area a, year y and member m is a * 1000 + y + m / 10; member A9 is secret for the first area. */
let made;
const files = () => (made ??= write());
function write() {
  const folder = mkdtempSync(join(tmpdir(), "gold-"));
  try {
    const text = `
import sys, datetime, hashlib
import pyarrow as pa, pyarrow.parquet as pq
folder = sys.argv[1]
def write(name, years, more):
    rows = [(m, a, y) for m in range(10) for a in range(2000) for y in range(years)]
    text = lambda f: pa.array([f(*r) for r in rows], pa.string())
    pq.write_table(pa.table({
        "date_key": pa.array([datetime.date(2006 + y, 1, 1) for _, _, y in rows], pa.date32()),
        "value": pa.array([None if (m, a) == (9, 0) else a * 1000 + 2006 + y + m / 10 + more for m, a, y in rows], pa.float64()),
        "unit_key": text(lambda m, a, y: "persons"),
        "observation_status_key": text(lambda m, a, y: "C" if (m, a) == (9, 0) else "P" if y == 19 else "A"),
        "series_key": text(lambda m, a, y: f"gus:B1|TERC:{a:04}|{m}"),
        "measure_key": text(lambda m, a, y: "gus:B1:persons"),
        "geography_key": text(lambda m, a, y: f"TERC:{a:04}"),
        "geography_sk": pa.array([int(hashlib.md5(str(a).encode()).hexdigest()[:15], 16) for _, a, _ in rows], pa.int64()),
        "breakdown_sk": pa.array([9007199254740993 + m for m, _, _ in rows], pa.int64()),
        "source_system": text(lambda m, a, y: "gus"),
        "gold_block": text(lambda m, a, y: "rule:gus:B1"),
        "frequency": text(lambda m, a, y: "A"),
        "raw_sha256": text(lambda m, a, y: hashlib.sha256(f"{a}".encode()).hexdigest()),
    }), f"{folder}/{name}", compression="zstd", row_group_size=50_000)
write("old", 20, 0)
write("new", 1, 0.5)
`;
    const names = ["python3.12", "python3"];
    const done = names.map((name) => () => spawnSync(name, ["-c", text, folder], { cwd: ROOT, encoding: "utf8" })).reduce((found, run) => (found && !found.error ? found : run()), undefined);
    if (done.status) throw new Error(done.stderr.trim().split("\n").at(-1));
    return { [OLD]: readFileSync(join(folder, "old")), [NEW]: readFileSync(join(folder, "new")) };
  } finally {
    rmSync(folder, { recursive: true });
  }
}
const block = (name, body) => ({
  measure: "gus:B1:persons",
  areas: AREAS.map((area) => ({ key: area, name_pl: area, name_en: area, level: "commune", parent: "" })),
  periods: YEARS,
  breakdowns: [{ name: "age", total: "_T", members: AGES.map((age) => ({ key: age, name_pl: age, name_en: age })) }],
  keys: { "gus:B1:persons": 1 },
  combinations: Object.fromEntries(AGES.map((age, n) => [key(n), { age }])),
  limits: {},
  files: [{ key: name, bytes: body.length }],
});
const lake = (name = OLD) => ({ ...files(), "06_published/portal/v1/blocks/gus:B1:persons.json": block(name, files()[name]) });

/** The 95th of 100 times. */
const slow = (times) => [...times].sort((a, b) => a - b)[Math.ceil(times.length * 0.95) - 1];
const verdict = (times, limit) => (slow(times) <= limit ? `95th: ${limit} s or less` : `95th: ${slow(times).toFixed(1)} s, at most ${limit} s: the issue goes back with the numbers`);

const cases = new Cases();
const program = `
import { readValues } from "@/explorer/values/read";
Object.assign(window, {
  readValues,
  times: async (choices) => { const out = []; let cells = 0; for (const c of choices) { const from = performance.now(); cells = (await readValues({ measure: "gus:B1:persons", ...c })).length; out.push((performance.now() - from) / 1000); } return { out, cells }; },
});`;
const first = once(async () => {
  if (!readFileSync(join(APP, "src/explorer/values/read.ts"), "utf8")) throw new Error("read.ts is empty");
  const screen = await portal({ files: lake(), more: program, visit: "/nothing-here" });
  screen.page.setDefaultTimeout(60_000);
  await screen.page.waitForFunction(() => window.readValues);
  return screen;
});
const read = async (choice, screen) => (screen ?? (await first())).page.evaluate((c) => window.readValues({ measure: "gus:B1:persons", ...c }), choice);
/** The same page on a line of 50 Mbit/s, nothing kept, after the engine has started. */
const measured = async (choices) => {
  const screen = await first();
  await read({ areas: ["TERC:0000"], periods: ["2006"] });
  const line = await screen.context.newCDPSession(screen.page);
  await line.send("Network.enable");
  await line.send("Network.setCacheDisabled", { cacheDisabled: true });
  await line.send("Network.emulateNetworkConditions", { offline: false, latency: 20, downloadThroughput: 6_250_000, uploadThroughput: 6_250_000 });
  try {
    return await screen.page.evaluate((c) => window.times(c), choices);
  } finally {
    await line.detach();
  }
};
const sorted = (values) => values.map((v) => [v.area, v.period, v.breakdowns, v.value, v.code]).sort((a, b) => (JSON.stringify(a) < JSON.stringify(b) ? -1 : 1));

await cases.same("S-EXPL-003-1", "the values are those of the file: total, one member, a code", async () => [
  sorted(await read({ areas: ["TERC:0007", "TERC:1999"], periods: ["2024", "2025"] })),
  sorted(await read({ areas: ["TERC:0000"], periods: ["2006"], breakdowns: { age: ["A1", "A9"] } })),
  await read({ areas: ["TERC:9999"], periods: ["2024"] }),
], [
  [["TERC:0007", "2024", { age: "_T" }, 9024, ""], ["TERC:0007", "2025", { age: "_T" }, 9025, "provisional"], ["TERC:1999", "2024", { age: "_T" }, 2001024, ""], ["TERC:1999", "2025", { age: "_T" }, 2001025, "provisional"]],
  [["TERC:0000", "2006", { age: "A1" }, 2006.1, ""], ["TERC:0000", "2006", { age: "A9" }, null, "secret"]],
  [],
]);
await cases.same("S-EXPL-003-1", "10,000 cells, loaded 100 times => 95th: 3 s or less", async () => {
  const { out, cells } = await measured(Array.from({ length: 100 }, (_, n) => ({ areas: AREAS.slice(n * 15, n * 15 + 500), periods: YEARS })));
  return cells === 10_000 ? verdict(out, 3) : `${cells} cells`;
}, "95th: 3 s or less");
// 10 times here: 100 times would take longer than a check may take.
await cases.same("S-EXPL-003-2", "400,000 cells, loaded 10 times => 95th: 15 s or less", async () => {
  const { out, cells } = await measured(Array(10).fill({ areas: AREAS, periods: YEARS, breakdowns: { age: AGES } }));
  return cells === 400_000 ? verdict(out, 15) : `${cells} cells`;
}, "95th: 15 s or less");
await cases.same("S-EXPL-003-3", "95th: 6 s => issue goes back with the numbers", async () => (await first()) && verdict([...Array(94).fill(1), ...Array(6).fill(6)], 3), "95th: 6.0 s, at most 3 s: the issue goes back with the numbers");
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
