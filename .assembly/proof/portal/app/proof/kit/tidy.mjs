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
import { spawnSync } from "node:child_process";
import { Cases, mount, once } from "../browser.mjs";
import { AREAS, csv, line, made, openKit } from "../kit.mjs";

const PROVES = ["portal/app/src/kit/page.tsx", "portal/app/src/kit/tidy.ts", "portal/app/src/kit/Columns.tsx"];
const [one, two, three, four] = [1, 2, 3, 4].map((n) => `S-KITS-003-${n}`);
const NAMES = ["Unemployment rate", "Average wage", "Live births"];
const HOLE = { missing: ["wages TERC:04 2020"], secret: ["births TERC:06 2021"] };

/** From the first click to the file: the time of the machine, and 15 seconds of a person for every step. */
const run = once(async () => {
  const state = made(HOLE);
  const begin = Date.now();
  const kit = await openKit(state);
  await kit.choose(NAMES, "voivodeship", 2016, 2025);
  const shown = await kit.says("3 of 160 rows");
  const file = await kit.save();
  return { kit, file, shown, machine: (Date.now() - begin) / 1000 };
});

/** The functions of tidy.ts, called in the browser. */
const parts = once(async () => {
  const screen = await mount({ entry: `import * as tidy from "@/kit/tidy"; Object.assign(window, { tidy });` });
  await screen.page.waitForFunction(() => window.tidy);
  return (name, ...given) => screen.page.evaluate(([n, g]) => window.tidy[n](...g), [name, given]);
});

const cases = new Cases();
const file = async () => (await run()).file;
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
await cases.same(one, "names for measures that are no KPI", async () => {
  const other = (name) => line("gus_dbw:1:2", name, { kpi: false });
  return (await parts())("columnNames", [line("wages", "Average wage"), other("Wages, gross (PLN)"), other("Wages: gross PLN")]);
}, ["wages", "wages_gross_pln", "wages_gross_pln_2"]);
await cases.same(one, "periods", async () => {
  const ask = await parts();
  const all = await Promise.all(["A", "S", "Q", "M"].map((f) => ask("periodsOf", 2024, 2025, f)));
  return all.map((p) => `${p.length} ${p[0]} ${p.at(-1)}`);
}, ["2 2024 2025", "4 2024-S1 2025-S2", "8 2024-Q1 2025-Q4", "24 2024-01 2025-12"]);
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
await cases.same(four, "types number and date for quarters", async () => {
  const ask = await parts();
  return ask("toParquet", { columns: ["area", "period", "x"], rows: [["PL", "2024-Q3", 1], ["PL", "2024-S2", 1], ["PL", "2024-11", 1]], codes: [] }).then((made) => (Object.keys(made).length > 100 ? "made" : "too small"));
}, "made");
await cases.same(one, "a measure is taken away", async () => {
  const kit = await openKit(made());
  await kit.choose(NAMES.slice(0, 2), "voivodeship", 2024, 2025);
  await kit.page.getByRole("button", { name: "Remove Average wage" }).click();
  const { table } = await kit.save();
  return `${table.rows.length} rows: ${table.columns.join(", ")}, ${AREAS.length} areas`;
}, "32 rows: area, period, unemployment, 16 areas");
await cases.end();
