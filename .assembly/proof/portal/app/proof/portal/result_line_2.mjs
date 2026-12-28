/*
Scenario check of PORT-042: the line under a result, numbers to the right, sums under a column.

Written by the architect before the code. The parts:

  src/components/table/ResultLine.tsx   the names of .assembly/agreed/portal/app/src/components/table/ResultLine.tsx. role="status":
        Done in 0.8 s, 1,234 rows, 5 columns               durationMs with one decimal; "under 0.1 s"; without it: Done, 1,234 rows, ...
        Done in 0.8 s, 1 row, 1 column
        Done in 0.8 s, 5 columns. Cut at row 100,000 of 2,000,000       truncated; without `total`: Cut at row 100,000
        The query returned no rows                          with "Done in 0.8 s" before it
        Running for 1.2 s, 500 rows so far
        The query failed                                    the text of the engine stays above it, where it is today
  src/components/workspace/SqlTab.tsx   shows ResultLine under every result, also while the query runs and when it failed. The yellow
        box "Showing the first ..." goes. When the result was cut, it counts the whole result once with
        executeQuery(`select count(*) as total from (<the query>)`) of the store, without a tab; ends that with a fault, the
        line says it without the total. A result without rows shows no "No data available." besides the line.
  src/components/table/TableRows.tsx    a column in which every value is a number (number or bigint; empty ones do not count) stands to
        the right, its head too (TableHead.tsx), and shows the same number of decimals in every row: the most that one of its
        values has, at most 6. A value that would then read 0 and is not 0 is shown as it is. The tooltip keeps the whole value.
        Under such a column a button with the name   Sum, average and count of price   ; pressed, the place under the column says
        sum 6, average 2, count 3   over the rows that the filter leaves, empty values left out, with at most 6 decimals.
*/
import { Cases } from "../browser.mjs";
import { line, state, under } from '../worlds/portal_result_line.mjs';

const PROVES = ["portal/app/src/components/workspace/SqlTab.tsx", "portal/app/src/components/table/*"];

const cases = new Cases();
await cases.same("S-PORT-042-1", "the workspace shows the line under a result", () => under("done"), "Done in 0.8 s, 1,234 rows, 5 columns");
await cases.same("S-PORT-042-2", "the workspace counts the whole result once and says where it was cut", async () => {
  const screen = await state("cut");
  const says = await screen.says("Cut at row 100,000 of 2,000,000");
  const asked = await screen.page.evaluate(() => window.asked);
  return [says, asked.length, asked[0]?.[1], /^select count\(\*\) as total from \(\s*select \* from big\s*\)/i.test(asked[0]?.[0]), (await screen.text()).includes("Showing the first")];
}, [true, 1, "", true, false]);
await cases.same("S-PORT-042-2", "the count fails: cut without the total; no count when nothing was cut", async () => {
  const lost = await state("lost");
  const text = await lost.says("Cut at row 100,000");
  return [text, (await lost.text()).includes("Cut at row 100,000 of"), await (await state("done")).page.evaluate(() => window.asked.length)];
}, [true, false, 0]);
await cases.same("S-PORT-042-3", '0 rows => "The query returned no rows"', async () => {
  const screen = await state("none");
  const text = await screen.text();
  return [text.includes("The query returned no rows"), text.includes("No data available."), (await line("none")).includes("Done in 0.8 s")];
}, [true, false, true]);
await cases.same("S-PORT-042-3", "running and failed look different", async () => {
  const failed = await state("failed");
  return [await line("runs"), await under("running"), await line("fault"), await under("failed"), (await failed.text()).includes("Table big does not exist")];
}, ["Running for 1.2 s, 1,500 rows so far", "Running for 1.2 s, 500 rows so far", "The query failed", "The query failed", true]);

await cases.end();
