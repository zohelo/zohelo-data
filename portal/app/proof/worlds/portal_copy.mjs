/*
What the checks of PORT-010 and its other parts build: the given data and how a page is read.

Written by the architect before the code; it holds no case itself.
*/

import { mount, once } from "../browser.mjs";
export const first = once(() =>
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
export const fresh = async () => {
  const screen = await (await first()).again();
  await screen.page.locator("tbody td").first().waitFor();
  return screen;
};
export const copy = async (columns, rows, decimal = ",", header = false) => (await first()).page.evaluate((all) => window.copyCells(...all), [columns, rows, decimal, header]);
export const cell = (screen, row, column) => screen.page.locator(`tbody tr[data-index="${row}"] td`).nth(column);
/** What the clipboard holds after an action. */
export const copied = async (screen, act) => {
  await screen.page.evaluate(() => navigator.clipboard.writeText("nothing"));
  await act();
  await screen.page.waitForFunction(async () => (await navigator.clipboard.readText()) !== "nothing", undefined, { polling: 50 });
  return screen.page.evaluate(() => navigator.clipboard.readText());
};
export const select = async (screen, from, to) => {
  await cell(screen, ...from).click();
  await cell(screen, ...to).click({ modifiers: ["Shift"] });
};
export const seen = (text) => text.replaceAll("\t", "<tab>");
