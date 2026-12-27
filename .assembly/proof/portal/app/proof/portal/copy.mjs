/*
Scenario check of PORT-010: cells are copied so that a Polish Excel reads them.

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
import { Cases, mount, once } from "../browser.mjs";

const PROVES = ["portal/app/src/components/table/copyCells.ts", "portal/app/src/components/table/TableRows.tsx", "portal/app/src/components/table/ResultLine.tsx"];

const cases = new Cases();
const first = once(() =>
  mount({
    entry: `
      import { createRoot } from "react-dom/client";
      import { Toaster } from "sonner";
      import Table from "@/components/table/DuckUItable";
      import Line from "@/components/table/ResultLine";
      import { copyCells } from "@/components/table/copyCells";
      window.copyCells = (columns, rows, decimal, header) => copyCells(columns, rows, { decimal, header });
      const day = new Date(Date.UTC(2026, 11, 24));
      window.kinds = () => copyCells(["a"], [[-0.5], [1234567.25], [12345678901234567890n], [null], [undefined], [day], [{ a: 1n }], ["1.5"], [true], [""]], { decimal: ",", header: false });
      const rows = [{ value: 1234.5, count: 2, name: "one" }, { value: 0.25, count: 3n, name: "a\\tb" }, { value: 3, count: null, name: "three" }];
      const result = { columns: ["value", "count", "name"], columnTypes: [], data: rows, rowCount: 3, durationMs: 100 };
      createRoot(document.getElementById("root")!).render(<div style={{ height: 500 }}><Table data={rows} /><Line result={result} /><Line running={{ rows: 1, elapsedMs: 1 }} /><Toaster /></div>);`,
  })
);
const fresh = async () => {
  const screen = await (await first()).again();
  await screen.page.locator("tbody td").first().waitFor();
  return screen;
};
const copy = async (columns, rows, decimal = ",", header = false) => (await first()).page.evaluate((all) => window.copyCells(...all), [columns, rows, decimal, header]);
const cell = (screen, row, column) => screen.page.locator(`tbody tr[data-index="${row}"] td`).nth(column);
/** What the clipboard holds after an action. */
const copied = async (screen, act) => {
  await screen.page.evaluate(() => navigator.clipboard.writeText("nothing"));
  await act();
  await screen.page.waitForFunction(async () => (await navigator.clipboard.readText()) !== "nothing", undefined, { polling: 50 });
  return screen.page.evaluate(() => navigator.clipboard.readText());
};
const select = async (screen, from, to) => {
  await cell(screen, ...from).click();
  await cell(screen, ...to).click({ modifiers: ["Shift"] });
};
const seen = (text) => text.replaceAll("\t", "<tab>");

await cases.same("S-PORT-010-1", '1234.5 and 2 => "1234,5<tab>2"', async () => {
  const screen = await fresh();
  await select(screen, [0, 0], [0, 1]);
  return seen(await copied(screen, () => screen.page.keyboard.press("Control+c")));
}, "1234,5<tab>2");
await cases.same("S-PORT-010-1", "other kinds of values", async () => (await first()).page.evaluate(() => window.kinds()), '-0,5\n1234567,25\n12345678901234567890\n\n\n2026-12-24 00:00:00\n"{""a"":""1""}"\n1.5\ntrue\n');
await cases.same("S-PORT-010-2", '1234.5 => "1234.5"', async () => copy(["v"], [[1234.5]], "."), "1234.5");
await cases.same("S-PORT-010-2", "the switch under the table, which stays after the page is opened again", async () => {
  const screen = await fresh();
  const sign = () => screen.page.getByLabel("Decimal sign");
  const before = await sign().evaluate((s) => s.selectedOptions[0].text);
  await sign().selectOption("1234.5");
  await select(screen, [0, 0], [0, 1]);
  const now = seen(await copied(screen, () => screen.page.keyboard.press("Control+c")));
  await screen.page.reload();
  return [before, now, await sign().evaluate((s) => s.selectedOptions[0].text)];
}, ["1234,5", "1234.5<tab>2", "1234.5"]);
await cases.same("S-PORT-010-3", '"a<tab>b" => quoted text in one cell', async () => [seen(await copy(["v", "w"], [["a\tb", 1]])), await copy(["v"], [["a\nb"], ['say "x"'], ["a, b"]]), await copy(["v"], [["a\rb"]])], ['"a<tab>b"<tab>1', '"a\nb"\n"say ""x"""\na, b', '"a\rb"']);
await cases.same("S-PORT-010-4", "2 x 3 => 2 lines, or 3 with header", async () => {
  const screen = await fresh();
  await select(screen, [0, 0], [1, 2]);
  const without = await copied(screen, () => screen.page.keyboard.press("Control+c"));
  await screen.page.getByLabel("with header").check();
  await screen.page.waitForTimeout(200);
  const found = await copied(screen, () => screen.page.keyboard.press("Control+c"));
  return [`${without.split("\n").length} lines, or ${found.split("\n").length} with header`, seen(without), seen(found.split("\n")[0])];
}, ["2 lines, or 3 with header", '1234,5<tab>2<tab>one\n0,25<tab>3<tab>"a<tab>b"', "value<tab>count<tab>name"]);
await cases.same("S-PORT-010-4", "cells picked one by one, from right to left, keep their place", async () => {
  const screen = await fresh();
  await cell(screen, 2, 2).click();
  await cell(screen, 0, 0).click({ modifiers: ["Control"] });
  return seen(await copied(screen, () => screen.page.keyboard.press("Control+c")));
}, "1234,5<tab>\n<tab>three");
await cases.same("S-PORT-010-4", "the whole result, one button although two lines are shown", async () => {
  const screen = await fresh();
  return [await screen.page.getByRole("button", { name: "Copy all" }).count(), seen(await copied(screen, () => screen.page.getByRole("button", { name: "Copy all" }).click()))];
}, [1, '1234,5<tab>2<tab>one\n0,25<tab>3<tab>"a<tab>b"\n3<tab><tab>three']);

await cases.end();
