/*
Scenario check of KITS-016: one tidy file from any KPIs.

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
import { spawnSync } from "node:child_process";
import { Cases } from "../browser.mjs";

import { file, run } from '../worlds/kit_tidy.mjs';

const PROVES = ["portal/app/src/kit/page.tsx", "portal/app/src/kit/tidy.ts", "portal/app/src/kit/Columns.tsx"];

const three = "S-KITS-016-3";
const four = "S-KITS-016-4";

const cases = new Cases();
await cases.same(three, "script of 14 steps", async () => {
  const { kit, machine } = await run();
  if (kit.steps !== 14) return `${kit.steps} steps`;
  if (machine >= 60) return `the machine took ${machine} seconds`;
  return machine + kit.steps * 15 < 300 ? "under 5 minutes" : `${machine + kit.steps * 15} seconds`;
}, "under 5 minutes");
await cases.same(four, "Parquet", async () => {
  const program = `
import io, sys
import pyarrow as pa, pyarrow.parquet as pq
t = pq.read_table(io.BytesIO(sys.stdin.buffer.read()))
kind = lambda c: "number" if pa.types.is_float64(c.type) else "date" if pa.types.is_date(c.type) else "text" if pa.types.is_string(c.type) or pa.types.is_large_string(c.type) else str(c.type)
rows = {(r["area"], str(r["period"])): r for r in t.to_pylist()}
print(", ".join(f"{c.name} {kind(c)}" for c in t.schema), "|", t.num_rows, rows["TERC:04", "2020-01-01"]["wages"], rows["TERC:04", "2021-01-01"]["wages"])`;
  const done = spawnSync("python3", ["-c", program], { input: (await file()).files["table.parquet"] });
  return done.status ? done.stderr.toString().slice(-300) : done.stdout.toString().trim();
}, "area text, period date, unemployment number, wages number, births number | 160 None 5061.0");
await cases.end();
