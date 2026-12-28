/*
What the checks of EXPL-003 and its other parts build: the given data and how a page is read.

Written by the architect before the code; it holds no case itself.
*/

import { spawnSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { once, portal, ROOT, APP } from "../browser.mjs";

export const OLD = "04_gold/gus/fact_population_annual/B1/r1.aaaa.parquet";
export const NEW = "04_gold/gus/fact_population_annual/B1/r2.bbbb.parquet";
export const YEARS = Array.from({ length: 20 }, (_, n) => `${2006 + n}`);
export const AREAS = Array.from({ length: 2000 }, (_, n) => `TERC:${String(n).padStart(4, "0")}`);
export const AGES = Array.from({ length: 10 }, (_, n) => (n ? `A${n}` : "_T"));
/** breakdown_sk is larger than what a number of JavaScript holds exactly. */
export const key = (n) => String(9007199254740993n + BigInt(n));

/** The file: the value of area a, year y and member m is a * 1000 + y + m / 10; member A9 is secret for the first area. */
export let made;
export const files = () => (made ??= write());
export function write() {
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
export const block = (name, body) => ({
  measure: "gus:B1:persons",
  areas: AREAS.map((area) => ({ key: area, name_pl: area, name_en: area, level: "commune", parent: "" })),
  periods: YEARS,
  breakdowns: [{ name: "age", total: "_T", members: AGES.map((age) => ({ key: age, name_pl: age, name_en: age })) }],
  keys: { "gus:B1:persons": 1 },
  combinations: Object.fromEntries(AGES.map((age, n) => [key(n), { age }])),
  limits: {},
  files: [{ key: name, bytes: body.length }],
});
export const lake = (name = OLD) => ({ ...files(), "06_published/portal/v1/blocks/gus:B1:persons.json": block(name, files()[name]) });

/** The 95th of 100 times. */
export const slow = (times) => [...times].sort((a, b) => a - b)[Math.ceil(times.length * 0.95) - 1];
export const verdict = (times, limit) => (slow(times) <= limit ? `95th: ${limit} s or less` : `95th: ${slow(times).toFixed(1)} s, at most ${limit} s: the issue goes back with the numbers`);
export const program = `
import { readValues } from "@/explorer/values/read";
Object.assign(window, {
  readValues,
  times: async (choices) => { const out = []; let cells = 0; for (const c of choices) { const from = performance.now(); cells = (await readValues({ measure: "gus:B1:persons", ...c })).length; out.push((performance.now() - from) / 1000); } return { out, cells }; },
});`;
export const first = once(async () => {
  if (!readFileSync(join(APP, "src/explorer/values/read.ts"), "utf8")) throw new Error("read.ts is empty");
  const screen = await portal({ files: lake(), more: program, visit: "/nothing-here" });
  screen.page.setDefaultTimeout(60_000);
  await screen.page.waitForFunction(() => window.readValues);
  return screen;
});
export const read = async (choice, screen) => (screen ?? (await first())).page.evaluate((c) => window.readValues({ measure: "gus:B1:persons", ...c }), choice);
/** The same page on a line of 50 Mbit/s, nothing kept, after the engine has started. */
export const measured = async (choices) => {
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
export const sorted = (values) => values.map((v) => [v.area, v.period, v.breakdowns, v.value, v.code]).sort((a, b) => (JSON.stringify(a) < JSON.stringify(b) ? -1 : 1));
