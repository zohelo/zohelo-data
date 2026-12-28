/*
What the checks of KITS-005 and its other parts build: the given data and how a page is read.

Written by the architect before the code; it holds no case itself.
*/

import { once } from "../browser.mjs";
import { csv, made, openKit } from "../kit.mjs";
export const FACTS = ["name", "label", "unit", "source", "terms", "load date", "codes", "share missing"];

export const saved = once(async () => {
  const state = made({ missing: ["wages TERC:04 2020", "wages TERC:06 2020"], secret: ["wages TERC:08 2021"] });
  state.lines[1].loaded = "2026-12-20";
  const kit = await openKit(state);
  await kit.choose(["Unemployment rate", "Average wage", "Live births"], "voivodeship", 2016, 2025);
  return { file: await kit.save(), address: kit.screen.address + kit.address() };
});
export const files = async () => (await saved()).file.files;
export const book = async () => csv((await files())["codebook.csv"]);

/** What the standard for data packages finds wrong. */
export function faults(data, table) {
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
