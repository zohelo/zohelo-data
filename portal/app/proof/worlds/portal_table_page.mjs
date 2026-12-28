/*
What the checks of PORT-018 and its other parts build: the given data and how a page is read.

Written by the architect before the code; it holds no case itself.
*/

import { mount, once, plain } from "../browser.mjs";

export const CATALOGUE = "06_published/portal/v1/catalogue.json";
export const names = ["geography_key", "date_key", "measure_key", "value", "value_common_unit", "status_key", "source_key", "loaded_at", "run_id", "unit_key", "breakdown_key"];
export const columnsOf = (table, list) => list.map((name) => ({ kind: "column", name: `${table}.${name}`, table, type: name === "date_key" ? "date" : name.startsWith("value") ? "number" : "text", description: `Meaning of ${name}`, empty: { value: 0.0213, value_common_unit: 0.0842, status_key: 0.0002 }[name] ?? 0 }));
export const table = (name, more = {}) => ({ kind: "table", name, name_en: "Prices, monthly", row: "one value per indicator, area, month and source", rows: 18204551, sources: ["gus_bdl", "eurostat"], publisher: "Statistics Poland", terms: "Free use with credit.", state: "good", dates: { data: "2026-12-19", checked: "2026-12-21", changed: "2026-12-20" }, checks: { passed: 14, run: "2026-12-21T02:24:00Z", failed: [] }, ...more });
export const NAME = "gold.fact_prices_monthly";
export const catalogue = (entry) => ({ [CATALOGUE]: { made: "2026-12-27T03:42:00Z", entries: [{ kind: "source", name: "gus_bdl", name_en: "Local Data Bank" }, table("silver.other", { name_en: "Other" }), ...columnsOf("silver.other", ["x"]), entry, ...columnsOf(entry.name, names)] } });
export const failed = { passed: 14, run: "2026-12-26T02:24:00Z", failed: [{ name: "fact_grain", text: "3 values twice", since: "2026-12-26" }] };
export const origin = `export default ({ name, onOpen }) => {
  if (globalThis.originBroken) throw new Error("503");
  return <p>origin of {name} <button onClick={() => onOpen("silver.dbw")}>step table</button> <button onClick={() => onOpen("source:gus_bdl")}>step source</button></p>;
};`;
// Origin of CAT-007 is replaced, so that this check does not depend on what it reads.
export const first = once(() => mount({ page: "src/tablepage/page.tsx", visit: `/table/${NAME}`, files: catalogue(table(NAME)), extra: { "catalogue/origin/Origin.tsx": origin } }));
export const visit = async (files, name = NAME) => (await first()).again({ files, visit: `/table/${name}` });
export const region = (screen, name) => screen.page.getByRole("region", { name, exact: true });
export const read = async (screen, name) => plain(await region(screen, name).innerText());
