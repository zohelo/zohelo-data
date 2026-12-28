/*
Scenario check of KITS-015: one tidy file from any KPIs.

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
import { csv } from "../kit.mjs";
import { file, parts, run } from '../worlds/kit_tidy.mjs';

const PROVES = ["portal/app/src/kit/page.tsx", "portal/app/src/kit/tidy.ts", "portal/app/src/kit/Columns.tsx"];

const one = "S-KITS-015-1";
const two = "S-KITS-015-2";

const cases = new Cases();
await cases.same(one, "3 KPIs, 16, 10", async () => {
  const { table } = await file();
  const [area, period, ...variables] = table.columns;
  return `${table.rows.length} rows: ${area}, ${period}, ${variables.length} variables`;
}, "160 rows: area, period, 3 variables");
await cases.same(one, "the names of the columns", async () => (await file()).table.columns, ["area", "period", "unemployment", "wages", "births"]);
await cases.same(one, "every area with every year once", async () => new Set((await file()).table.rows.map(([area, period]) => `${area} ${period}`)).size, 160);
await cases.same(one, "a row", async () => (await file()).table.rows.find(([area, period]) => area === "TERC:04" && period === "2021"), ["TERC:04", "2021", 12061, 5061, 6061]);
await cases.same(one, "what the page says", async () => (await run()).shown, true);
await cases.same(one, "the name of the file", async () => (await file()).name, "kit-2026-12-23.zip");
await cases.same(two, "1 missing, row kept", async () => (await file()).table.rows.find(([area, period]) => area === "TERC:04" && period === "2020"), ["TERC:04", "2020", 12060, "", 6060]);
await cases.same(two, "its code", async () => {
  const kept = (await file()).table.rows.some(([area, period, , wages]) => area === "TERC:04" && period === "2020" && wages === "");
  const code = csv((await file()).files["codes.csv"]).find((row) => row.area === "TERC:04")?.code;
  return `${kept ? "row kept" : "no row"}, code "${code}"`;
}, 'row kept, code "missing"');
await cases.same(two, "all codes", async () => csv((await file()).files["codes.csv"]).map((row) => Object.values(row).join(" ")).sort(), ["TERC:04 2020 wages missing", "TERC:06 2021 births secret"]);
await cases.same(two, "0 is a value, provisional is told", async () => {
  const values = [{ area: "PL", period: "2024", breakdowns: {}, value: 0, code: "" }, { area: "PL", period: "2025", breakdowns: {}, value: 5, code: "provisional" }];
  return (await parts())("tidy", [{ name: "x", values }], ["PL"], ["2024", "2025"]);
}, { columns: ["area", "period", "x"], rows: [["PL", "2024", 0], ["PL", "2025", 5]], codes: [{ area: "PL", period: "2025", column: "x", code: "provisional" }] });
await cases.end();
