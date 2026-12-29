/*
Scenario check of PORT-045: cells are copied so that a Polish Excel reads them.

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
import { cell, copied, fresh, seen, select } from '../worlds/portal_copy.mjs';

const PROVES = ["portal/app/src/components/table/TableRows.tsx", "portal/app/src/components/table/copyCells.ts", "portal/app/src/components/table/ResultLine.tsx"];

const cases = new Cases();

await cases.same("S-PORT-045-1", '1234.5 and 2 => "1234,5<tab>2"', async () => {
  const screen = await fresh();
  await select(screen, [0, 0], [0, 1]);
  return seen(await copied(screen, () => screen.page.keyboard.press("Control+c")));
}, "1234,5<tab>2");
await cases.same("S-PORT-045-4", "cells picked one by one, from right to left, keep their place", async () => {
  const screen = await fresh();
  await cell(screen, 2, 2).click();
  await cell(screen, 0, 0).click({ modifiers: ["Control"] });
  return seen(await copied(screen, () => screen.page.keyboard.press("Control+c")));
}, "1234,5<tab>\n<tab>three");

await cases.end();
