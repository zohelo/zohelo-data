/*
Scenario check of KITS-018: codebook and citation.

Written by the architect before the code. The names stand in .assembly/agreed/portal/app/src/kit/ (codebook.ts, citation.ts); the parts of
the explorer are stand-ins from portal/app/proof/kit.mjs. The page adds three files to the one it saves: "codebook.csv" (codebook and toCsv),
"citation.txt" (text) and "datapackage.json" (dataPackage, as JSON). Whether datapackage.json has a fault is judged here by the rules of the
standard, version 1 (https://specs.frictionlessdata.io/data-package/ and table-schema).
*/
import { Cases } from "../browser.mjs";

import { faults, files, saved } from '../worlds/kit_codebook.mjs';

const PROVES = ["portal/app/src/kit/citation.ts", "portal/app/src/kit/page.tsx", "portal/app/src/kit/codebook.ts"];

const two = "S-KITS-018-2";
const three = "S-KITS-018-3";

const cases = new Cases();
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
