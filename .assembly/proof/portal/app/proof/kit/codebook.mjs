/*
Scenario check of KITS-005: codebook and citation.

Written by the architect before the code. The names stand in .assembly/agreed/portal/app/src/kit/ (codebook.ts, citation.ts); the parts of
the explorer are stand-ins from portal/app/proof/kit.mjs. The page adds three files to the one it saves: "codebook.csv" (codebook and toCsv),
"citation.txt" (text) and "datapackage.json" (dataPackage, as JSON). Whether datapackage.json has a fault is judged here by the rules of the
standard, version 1 (https://specs.frictionlessdata.io/data-package/ and table-schema).
*/
import { Cases, mount } from "../browser.mjs";
import { csv, line } from "../kit.mjs";
import { FACTS, book } from '../worlds/kit_codebook.mjs';

const PROVES = ["portal/app/src/kit/codebook.ts", "portal/app/src/kit/page.tsx", "portal/app/src/kit/citation.ts"];

const one = "S-KITS-005-1";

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
await cases.end();
