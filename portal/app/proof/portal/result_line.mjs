/*
Scenario check of PORT-008: the line under a result, numbers to the right, sums under a column.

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
import { line } from '../worlds/portal_result_line.mjs';

const PROVES = ["portal/app/src/components/table/ResultLine.tsx", "portal/app/src/components/table/*", "portal/app/src/components/workspace/SqlTab.tsx"];

const cases = new Cases();

await cases.same("S-PORT-008-1", '1,234 x 5, 0.8 s => "Done in 0.8 s, 1,234 rows, 5 columns"', () => line("done"), "Done in 0.8 s, 1,234 rows, 5 columns");
await cases.same("S-PORT-008-1", "one row in 12 ms, and a result kept without its time", async () => [await line("one"), await line("kept")], ["Done in under 0.1 s, 1 row, 1 column", "Done, 3 rows, 2 columns"]);
await cases.same("S-PORT-008-2", '2,000,000 rows => "Cut at row 100,000 of 2,000,000"', async () => [(await line("cut")).includes("Cut at row 100,000 of 2,000,000"), /Cut at row 100,000$/.test(await line("open"))], [true, true]);

await cases.end();
