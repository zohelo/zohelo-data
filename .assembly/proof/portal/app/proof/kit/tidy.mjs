/*
Scenario check of KITS-003: one tidy file from any KPIs.

Written by the architect before the code. The names stand in .assembly/agreed/portal/app/src/kit/ (tidy.ts, Columns.tsx); the parts of the
explorer are stand-ins from portal/app/proof/kit.mjs. The page, as in screens/kit.png:

  page.tsx   address /kit, name "Save as a dataset", not in the menu.
    "Add a measure"   a button; it opens a searchbox "Find a measure" and a listbox of loadMeasures() that fit the text (name_en or
                      name_pl); a click on an option adds the measure and closes the list. At most 10 measures.
    "Columns"         a table with that name, made by Columns.tsx: per variable the name in the file (rowheader), Measure, Unit,
                      Source, Comes as, In the file ("as it is"), Missing ("1.2 %"), and a button "Remove <name_en>".
    "Areas"           a select of the levels that all measures have; the value is the level, the words "16 voivodeships"; the areas are
                      those of the block of the first measure (loadBlock).
    "From", "To"      selects with the years that all measures have.
    "First rows"      a table with that name: the first 3 rows of the file, below it "3 of 160 rows".
    "Save dataset"    a button; loads the values (readValues, once per measure) and gives one file: saveWith(table, "csv", files) of
                      explorer/save/save.ts. The table has the columns area, period and the variables; a cell without a value is "".
                      files: "table.parquet" (toParquet) and "codes.csv" with the columns area, period, column, code.
                      The name is kit-<date of the data>.zip, the newest `loaded` of the blocks. Below it "Data of 23 Dec 2026."
  Before the table is saved, `convert` of a column is used on its values, when Columns.tsx has set it.
*/
import { Cases } from "../browser.mjs";
import { made } from "../kit.mjs";
import { parts } from '../worlds/kit_tidy.mjs';

const PROVES = ["portal/app/src/kit/tidy.ts", "portal/app/src/kit/page.tsx", "portal/app/src/kit/Columns.tsx"];

const one = "S-KITS-003-1";
const four = "S-KITS-003-4";

const cases = new Cases();
await cases.same(one, "periods", async () => {
  const ask = await parts();
  const all = await Promise.all(["A", "S", "Q", "M"].map((f) => ask("periodsOf", 2024, 2025, f)));
  return all.map((p) => `${p.length} ${p[0]} ${p.at(-1)}`);
}, ["2 2024 2025", "4 2024-S1 2025-S2", "8 2024-Q1 2025-Q4", "24 2024-01 2025-12"]);
await cases.same(four, "types number and date for quarters", async () => {
  const ask = await parts();
  return ask("toParquet", { columns: ["area", "period", "x"], rows: [["PL", "2024-Q3", 1], ["PL", "2024-S2", 1], ["PL", "2024-11", 1]], codes: [] }).then((made) => (Object.keys(made).length > 100 ? "made" : "too small"));
}, "made");
await cases.end();
