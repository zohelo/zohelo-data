/*
Scenario check of CAT-012: the door counts what is read.

Written by the architect before the code. portal/worker/src/catalogue/count.js has the names of
.assembly/agreed/portal/worker/src/catalogue/count.js and imports register from "../access/after.js"
(.assembly/agreed/portal/worker/src/access/after.js). What the coder also has to know:

  nameOf(address)   the address has no "?...". The name behind "kpi" has only small letters, digits and "_"; the one behind
                    "table" is two such words with a point between them. Anything else, also what cannot be decoded, is "".
  count()           writes nothing for "". The id in the name of the file is crypto.randomUUID(), so that two reads at the
                    same time never touch one file. Nothing but the three fields is written: no address, no person.
  At its end the file calls register(count).
*/
import { cpSync, existsSync, mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { Cases, ROOT, once } from "../browser.mjs";

const PROVES = ["portal/worker/src/catalogue/count.js"];

/** The file beside a stand-in of the door's list, which keeps what is registered. */
const loaded = once(async () => {
  const file = join(ROOT, "portal/worker/src/catalogue/count.js");
  if (!existsSync(file)) throw new Error("portal/worker/src/catalogue/count.js is missing");
  const folder = mkdtempSync(join(tmpdir(), "reads-"));
  for (const part of ["access", "catalogue"]) mkdirSync(join(folder, part));
  writeFileSync(join(folder, "package.json"), '{"type": "module"}');
  writeFileSync(join(folder, "access/after.js"), "export const all = []; export const register = (counter) => all.push(counter);");
  cpSync(file, join(folder, "catalogue/count.js"));
  const module = await import(pathToFileURL(join(folder, "catalogue/count.js")).href);
  return { ...module, all: (await import(pathToFileURL(join(folder, "access/after.js")).href)).all };
});
const today = () => new Date().toISOString().slice(0, 10);
/** What is stored after these reads: [address, reader]. */
const stored = async (...reads) => {
  const files = [];
  const env = { LAKEHOUSE: { put: async (key, body) => files.push([key, typeof body === "string" ? body : await new Response(body).text()]) } };
  const { all } = await loaded();
  await Promise.all(reads.map(([address, reader]) => all[0](address, reader, env)));
  return files;
};
const KPI = "/api/published/v1/kpi/unemployment_rate/series.parquet";
const PROGRAM = "/api/programs/values/kpi/unemployment_rate";

const cases = new Cases();
await cases.same("S-CAT-012-1", "5 and 2 => explorer 5, program 2", async () => {
  const files = await stored(...Array(5).fill([KPI, "explorer"]), ...Array(2).fill([PROGRAM, "program"]));
  const of = (reader) => files.filter(([, body]) => JSON.parse(body).reader === reader && JSON.parse(body).name === "kpi:unemployment_rate").length;
  return `explorer ${of("explorer")}, program ${of("program")}${new Set(files.map(([key]) => key)).size === 7 ? "" : ", files with the same name"}`;
}, "explorer 5, program 2");
await cases.same("S-CAT-012-1", "loading the file registers one function", async () => {
  const { all, count } = await loaded();
  return [all.length, all[0] === count];
}, [1, true]);
await cases.same("S-CAT-012-2", "1 count => 3 fields", async () => {
  const [[, body]] = await stored([KPI, "explorer"]);
  return `${Object.keys(JSON.parse(body)).length} fields`;
}, "3 fields");
await cases.same("S-CAT-012-2", "the table, the kind of reader and the day, in a file of that day", async () => {
  const [[key, body]] = await stored(["/api/table/gold.dim_sex", "portal"]);
  const right = JSON.stringify(JSON.parse(body)) === JSON.stringify({ name: "gold.dim_sex", reader: "portal", day: today() });
  return [right, key.startsWith(`_control/reads/${today()}/`) && /\/[0-9a-f-]{36}\.json$/.test(key)];
}, [true, true]);
await cases.same("S-CAT-012-3", "what an address names", async () => {
  const { nameOf } = await loaded();
  return ["/api/published/v1/kpi/wages/latest.json", "/api/programs/values/table/gold.dim_sex", "/api/table/gold%2Edim_sex", "/api/catalogue", "/api/kpi/", "/kpi/wages", "/api/kpi/Some%20one", "/api/table/dim_sex", "/api/table/a.b.c", "/api/kpi/%E0%A4%A", "/api/mykpi/wages"].map(nameOf);
}, ["kpi:wages", "gold.dim_sex", "gold.dim_sex", "", "", "", "", "", "", "", ""]);
await cases.same("S-CAT-012-3", "/api/catalogue => 0 files", async () => `${(await stored(["/api/catalogue", "portal"])).length} files`, "0 files");
await cases.end();
