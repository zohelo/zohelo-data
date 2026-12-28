/*
Scenario check of PORT-043: the line under a result, numbers to the right, sums under a column.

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
import { column, side, table } from '../worlds/portal_result_line.mjs';

const PROVES = ["portal/app/src/components/table/TableHead.tsx", "portal/app/src/components/table/TableRows.tsx", "portal/app/src/components/table/*", "portal/app/src/components/workspace/SqlTab.tsx"];

const cases = new Cases();
await cases.same("S-PORT-043-4", "1.5 and 10.25 => right, 1.50 and 10.25", async () => {
  const screen = await table();
  await screen.page.locator("tbody td").first().waitFor();
  const cells = await column(screen, 1);
  return `${await side(screen, "tbody tr[data-index='0'] td", 1)}, ${cells[0]} and ${cells[1]}`;
}, "right, 1.50 and 10.25");
await cases.same("S-PORT-043-4", "text and mixed columns stay left, whole numbers stand right, the head goes along", async () => {
  const screen = await table();
  const cells = [];
  for (const place of [0, 3, 4]) cells.push(await side(screen, "tbody tr[data-index='0'] td", place));
  return [cells, await side(screen, "thead th", 0), await side(screen, "thead th", 1), await column(screen, 3)];
}, [["left", "right", "left"], "left", "right", ["1", "2", "3"]]);
await cases.same("S-PORT-043-4", "at most 6 decimals, never a 0 that is none, the tooltip keeps the whole value", async () => {
  const screen = await table();
  return [await column(screen, 6), Number((await column(screen, 2))[0]), (await column(screen, 2))[1], await screen.page.locator("tbody tr[data-index='0'] td").nth(6).locator("[title]").first().getAttribute("title")];
}, [["0.300000", "1.000000", "2.000000"], 1e-7, "2.000000", "0.30000000000000004"]);

await cases.end();
