/*
Scenario check of PORT-046: cells are copied so that a Polish Excel reads them.

Written by the architect before the code. The parts:

  src/components/table/copyCells.ts    the names of .assembly/agreed/portal/app/src/components/table/copyCells.ts, and
        useCopySettings()              [settings, change]: the settings kept in the browser (localStorage), at first the comma and no
                                       header. A change is seen at once by everything that uses them.
        a cell                         number: 1234,5 with the comma, no spaces between thousands. bigint: its digits. Nothing: empty. A date as
                                       the table shows it: 2026-12-24 00:00:00. An object as JSON. A text stays as it is, also "1.5".
                                       A cell with a tab, a line break or a quote stands in quotes, quotes doubled.
  src/components/table/TableRows.tsx   Ctrl+C and "Copy" of the menu copy the selected cells with copyCells and these settings: rows as
                                       they stand, columns in the order of the table however they were selected. A cell of the
                                       rectangle that is not selected is empty.
  src/components/table/ResultLine.tsx  <select aria-label="Decimal sign"> with the options "1234,5" and "1234.5", a checkbox "with
                                       header", a button "Copy all", which copies the whole result. Not shown while a query runs,
                                       when it failed, or without rows.
*/
import { Cases } from "../browser.mjs";
import { copied, fresh, seen, select } from '../worlds/portal_copy.mjs';

const PROVES = ["portal/app/src/components/table/ResultLine.tsx", "portal/app/src/components/table/copyCells.ts", "portal/app/src/components/table/TableRows.tsx"];

const cases = new Cases();

await cases.same("S-PORT-046-2", "the switch under the table, which stays after the page is opened again", async () => {
  const screen = await fresh();
  const sign = () => screen.page.getByLabel("Decimal sign");
  const before = await sign().evaluate((s) => s.selectedOptions[0].text);
  await sign().selectOption("1234.5");
  await select(screen, [0, 0], [0, 1]);
  const now = seen(await copied(screen, () => screen.page.keyboard.press("Control+c")));
  await screen.page.reload();
  return [before, now, await sign().evaluate((s) => s.selectedOptions[0].text)];
}, ["1234,5", "1234.5<tab>2", "1234.5"]);
await cases.same("S-PORT-046-4", "2 x 3 => 2 lines, or 3 with header", async () => {
  const screen = await fresh();
  await select(screen, [0, 0], [1, 2]);
  const without = await copied(screen, () => screen.page.keyboard.press("Control+c"));
  await screen.page.getByLabel("with header").check();
  await screen.page.waitForTimeout(200);
  const found = await copied(screen, () => screen.page.keyboard.press("Control+c"));
  return [`${without.split("\n").length} lines, or ${found.split("\n").length} with header`, seen(without), seen(found.split("\n")[0])];
}, ["2 lines, or 3 with header", '1234,5<tab>2<tab>one\n0,25<tab>3<tab>"a<tab>b"', "value<tab>count<tab>name"]);
await cases.same("S-PORT-046-4", "the whole result, one button although two lines are shown", async () => {
  const screen = await fresh();
  return [await screen.page.getByRole("button", { name: "Copy all" }).count(), seen(await copied(screen, () => screen.page.getByRole("button", { name: "Copy all" }).click()))];
}, [1, '1234,5<tab>2<tab>one\n0,25<tab>3<tab>"a<tab>b"\n3<tab><tab>three']);

await cases.end();
