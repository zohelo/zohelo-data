/*
Scenario check of PORT-044: the line under a result, numbers to the right, sums under a column.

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
import { sums, table, under } from '../worlds/portal_result_line.mjs';

const PROVES = ["portal/app/src/components/table/TableHead.tsx", "portal/app/src/components/table/TableRows.tsx", "portal/app/src/components/table/*", "portal/app/src/components/workspace/SqlTab.tsx"];

const cases = new Cases();
await cases.same("S-PORT-044-5", "1, 2, 3 => sum 6, average 2, count 3", async () => (await sums(await table(), "count")).join(), "sum 6, average 2, count 3");
await cases.same("S-PORT-044-5", "decimals, and the place is under the column", async () => {
  const screen = await table();
  const all = await sums(screen, "price");
  const [under, head] = [await screen.page.getByText("sum 11.75, average 5.875, count 2").boundingBox(), await screen.page.locator("thead th").nth(1).boundingBox()];
  return [all.sort(), under.x + under.width > head.x && under.x < head.x + head.width, under.y > head.y];
}, [["sum 11.75, average 5.875, count 2", "sum 6, average 2, count 3"], true, true]);
await cases.same("S-PORT-044-5", "text and empty columns have no button; the filter counts", async () => {
  const screen = await (await table()).again();
  await screen.page.locator("tbody td").first().waitFor();
  const none = [];
  for (const name of ["name", "mixed", "empty"]) none.push(await screen.page.getByRole("button", { name: `Sum, average and count of ${name}` }).count());
  await screen.page.getByPlaceholder("Search all columns...").fill("10.25");
  await screen.page.waitForFunction(() => document.querySelectorAll("tbody tr[data-index]").length === 1);
  return [none, await sums(screen, "price")];
}, [[0, 0, 0], ["sum 10.25, average 10.25, count 1"]]);
await cases.same("S-PORT-044-5", "the head stays in view when the rows are scrolled", async () => {
  const { page } = await table();
  await page.locator("table").evaluate((t) => { let p = t; while (p && getComputedStyle(p).overflowY !== "auto") p = p.parentElement; p.scrollTop = p.scrollHeight; });
  await page.locator('tr[data-index="62"]').waitFor();
  return page.locator("thead").getByText("price", { exact: true }).isVisible();
}, true);

await cases.end();
