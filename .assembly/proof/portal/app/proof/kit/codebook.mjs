/*
Scenario check of KITS-005: codebook and citation.

Written by the architect before the code. The names stand in .assembly/agreed/portal/app/src/kit/ (codebook.ts, citation.ts); the parts of
the explorer are stand-ins from portal/app/proof/kit.mjs. The page adds three files to the one it saves: "codebook.csv" (codebook and toCsv),
"citation.txt" (text) and "datapackage.json" (dataPackage, as JSON). Whether datapackage.json has a fault is judged here by the rules of the
standard, version 1 (https://specs.frictionlessdata.io/data-package/ and table-schema).
*/
import { Cases, mount, once } from "../browser.mjs";
import { csv, line, made, openKit } from "../kit.mjs";

const PROVES = ["portal/app/src/kit/page.tsx", "portal/app/src/kit/codebook.ts", "portal/app/src/kit/citation.ts"];
const [one, two, three] = [1, 2, 3].map((n) => `S-KITS-005-${n}`);
const FACTS = ["name", "label", "unit", "source", "terms", "load date", "codes", "share missing"];

const saved = once(async () => {
  const state = made({ missing: ["wages TERC:04 2020", "wages TERC:06 2020"], secret: ["wages TERC:08 2021"] });
  state.lines[1].loaded = "2026-12-20";
  const kit = await openKit(state);
  await kit.choose(["Unemployment rate", "Average wage", "Live births"], "voivodeship", 2016, 2025);
  return { file: await kit.save(), address: kit.screen.address + kit.address() };
});
const files = async () => (await saved()).file.files;
const book = async () => csv((await files())["codebook.csv"]);

/** What the standard for data packages finds wrong. */
function faults(data, table) {
  const wrong = [];
  const types = ["string", "number", "integer", "boolean", "object", "array", "date", "time", "datetime", "year", "yearmonth", "duration", "geopoint", "geojson", "any"];
  const plainName = (n) => typeof n === "string" && /^[-a-z0-9._/]+$/.test(n);
  if (!Array.isArray(data.resources) || !data.resources.length) return ["no resources"];
  if (data.name !== undefined && !plainName(data.name)) wrong.push(`name ${data.name}`);
  for (const l of data.licenses ?? []) if (!l.name && !l.path) wrong.push("a licence without name and path");
  for (const s of data.sources ?? []) if (!s.title) wrong.push("a source without title");
  for (const c of data.contributors ?? []) if (!c.title) wrong.push("a contributor without title");
  if (data.created !== undefined && !/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d/.test(data.created)) wrong.push(`created ${data.created}`);
  const names = data.resources.map((r) => r.name);
  if (new Set(names).size !== names.length) wrong.push("two resources with one name");
  for (const r of data.resources) {
    if (!plainName(r.name)) wrong.push(`name of a resource: ${r.name}`);
    if (typeof r.path !== "string" || r.path.startsWith("/") || r.path.includes("..")) wrong.push(`path ${r.path}`);
    const fields = r.schema?.fields ?? [];
    for (const f of fields) if (!f.name || (f.type && !types.includes(f.type))) wrong.push(`field ${JSON.stringify(f)}`);
    if (JSON.stringify(fields.map((f) => f.name)) !== JSON.stringify(table.columns)) wrong.push(`${r.path}: fields are not the columns`);
    fields.forEach((f, n) => {
      const values = table.rows.map((row) => row[n]).filter((v) => v !== "");
      const fits = { number: (v) => typeof v === "number", string: (v) => typeof v === "string", year: (v) => /^\d{4}$/.test(v), yearmonth: (v) => /^\d{4}-\d\d$/.test(v) }[f.type];
      if (r.path.endsWith(".csv") && !(fits && values.every(fits))) wrong.push(`${f.name} is not ${f.type}`);
    });
  }
  return wrong;
}

const cases = new Cases();
await cases.same(one, "5 columns", async () => {
  const entries = await book();
  const whole = entries.filter((e) => Object.keys(e).join() === FACTS.join() && FACTS.every((f) => e[f]));
  return `${entries.length} entries with ${whole.length === entries.length ? FACTS.length : `not always ${FACTS.length}`} facts`;
}, "5 entries with 8 facts");
await cases.same(one, "the names are those of the file", async () => (await book()).map((e) => e.name), ["area", "period", "unemployment", "wages", "births"]);
await cases.same(one, "wages", async () => {
  const { codes, ...rest } = (await book()).find((e) => e.name === "wages");
  return [Object.values(rest), codes.includes("missing") && codes.includes("secret")];
}, [["wages", "Average wage", "PLN", "GUS", "CC BY 4.0", "2026-12-20", "1.9"], true]);
await cases.same(one, "area", async () => {
  const entry = (await book())[0];
  return [entry["share missing"], entry.unit];
}, ["0", "-"]);
await cases.same(one, "the way from months to years, and signs that need quotes", async () => {
  const { page } = await mount({ entry: `import * as program from "@/kit/codebook"; Object.assign(window, { program });` });
  await page.waitForFunction(() => window.program);
  const column = { name: "rate", told: "average of months", line: line("rate", 'Rate, "all" persons', { frequency: "M" }) };
  const block = { measure: "rate", publisher: "GUS", terms: "free,\nwith the source", loaded: "2026-12-23", link: "", areas: [], periods: [], breakdowns: [], files: [] };
  const table = { columns: ["area", "period", "rate"], rows: [["PL", "2024", 5]], codes: [] };
  const text = await page.evaluate(([t, c, b]) => window.program.toCsv(window.program.codebook(t, [c], { rate: b })), [table, column, block]);
  const entry = csv(text)[2];
  return [entry.label, entry.terms, entry.codes];
}, ['Rate, "all" persons, average of months', "free,\nwith the source", "-"]);
await cases.same(two, "citation", async () => {
  const { address } = await saved();
  const text = (await files())["citation.txt"];
  const parts = ["zohelo (2026)", "Unemployment rate, Average wage and Live births, 16 voivodeships, 2016 to 2025", "data of 23 Dec 2026", "Version 2026.12.23", address];
  const lost = parts.filter((part) => !text.includes(part));
  return lost.length ? `without ${lost.join(" and ")}: ${text}` : `${parts.length} parts`;
}, "5 parts");
await cases.same(two, "for BibTeX", async () => {
  const text = (await files())["citation.txt"];
  return ["author", "title", "year", "version", "url"].filter((part) => !new RegExp(`${part}\\s*=\\s*[{"]`).test(text));
}, []);
await cases.same(three, "datapackage.json", async () => {
  const wrong = faults(JSON.parse((await files())["datapackage.json"]), (await saved()).file.table);
  return wrong.length ? wrong : "valid";
}, "valid");
await cases.same(three, "what it names", async () => {
  const data = JSON.parse((await files())["datapackage.json"]);
  return [data.resources.map((r) => r.path).sort(), data.version, data.sources.map((s) => s.title)];
}, [["table.csv", "table.parquet"], "2026.12.23", ["GUS"]]);
await cases.end();
