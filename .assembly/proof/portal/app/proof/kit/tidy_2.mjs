/*
Scenario check of KITS-014: one tidy file from any KPIs.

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
import { AREAS, line, made, openKit } from "../kit.mjs";
import { NAMES, parts } from '../worlds/kit_tidy.mjs';

const PROVES = ["portal/app/src/kit/Columns.tsx", "portal/app/src/kit/page.tsx", "portal/app/src/kit/tidy.ts"];

const one = "S-KITS-014-1";

const cases = new Cases();
await cases.same(one, "names for measures that are no KPI", async () => {
  const other = (name) => line("gus_dbw:1:2", name, { kpi: false });
  return (await parts())("columnNames", [line("wages", "Average wage"), other("Wages, gross (PLN)"), other("Wages: gross PLN")]);
}, ["wages", "wages_gross_pln", "wages_gross_pln_2"]);
await cases.same(one, "a measure is taken away", async () => {
  const kit = await openKit(made());
  await kit.choose(NAMES.slice(0, 2), "voivodeship", 2024, 2025);
  await kit.page.getByRole("button", { name: "Remove Average wage" }).click();
  const { table } = await kit.save();
  return `${table.rows.length} rows: ${table.columns.join(", ")}, ${AREAS.length} areas`;
}, "32 rows: area, period, unemployment, 16 areas");
await cases.end();
