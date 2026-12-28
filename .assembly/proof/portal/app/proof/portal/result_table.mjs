/*
Scenario check of PORT-007: the result table is divided. Nothing that a person sees changes.

Written by the architect before the code. The six files, at most 500 lines each:

  DuckUItable.tsx   the component with its props of today, the state, the toolbar, the pages.
  TableHead.tsx     the head with sorting and the width of columns; how a column and its cells are drawn.
  TablePanels.tsx   the panels for columns and for the view, the menu "Export", the pages.
  TableMenu.tsx     the menu of the right mouse button, and the sign that counts the selected cells.
  TableRows.tsx     the rows, only those in view; the selection of cells, its keys (Ctrl+A, Ctrl+C, Escape) and copying.
                    Copying stands here and nowhere else, because PORT-010 changes it here.
  exportFiles.ts    the names of .assembly/agreed/portal/app/src/components/table/exportFiles.ts. The menus "Export" and "Save to
                    Folder" are made from ways(); the four ways to save to a folder and the four downloads take their content
                    from fileOf(), so each is written once. Nothing is refused yet.

The cases with a browser hold on the code of before as well: they say what must stay.
*/
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { APP, Cases, mount, once, plain } from "../browser.mjs";

const PROVES = ["portal/app/src/components/table/*"];

const FOLDER = join(APP, "src/components/table");
const FILES = ["DuckUItable.tsx", "TableHead.tsx", "TableRows.tsx", "TablePanels.tsx", "TableMenu.tsx", "exportFiles.ts"];
const text = (name) => (existsSync(join(FOLDER, name)) ? readFileSync(join(FOLDER, name), "utf8") : undefined);

const cases = new Cases();
const first = once(() =>
  mount({
    width: 1400,
    height: 900,
    entry: `
      import { createRoot } from "react-dom/client";
      import { Toaster } from "sonner";
      import Table from "@/components/table/DuckUItable";
      const rows = Array.from({ length: 2000 }, (_, i) => ({
        name: "n" + i, value: (i * 7919) % 2000, big: BigInt(i) * 10n ** 15n, day: i % 2 ? null : new Date(Date.UTC(2026, 0, 1 + (i % 28))), more: { a: i }, "with, comma": i === 0 ? 'x, "y"' : "z",
      }));
      createRoot(document.getElementById("root")!).render(<div style={{ height: 800 }}><Table data={rows} /><Toaster /></div>);`,
  })
);
const fresh = async () => {
  const screen = await (await first()).again();
  await screen.page.locator("tbody td").first().waitFor();
  return screen;
};
/** The first cells of the rows on the page, one list per row. */
const rows = (screen, count, from = 0) => screen.page.locator("tbody tr[data-index]").evaluateAll((all, [f, c]) => all.slice(f, f + c).map((tr) => [...tr.cells].map((td) => td.innerText.trim())), [from, count]);
const cell = (screen, row, column) => screen.page.locator(`tbody tr[data-index="${row}"] td`).nth(column);
const head = (screen, name) => screen.page.locator("thead").getByText(name, { exact: true });
const clipboard = (screen) => screen.page.evaluate(() => navigator.clipboard.readText());
/** The number of the row that holds a value. */
const of = (value) => Array.from({ length: 2000 }, (_, i) => i).find((i) => (i * 7919) % 2000 === value);

await cases.same("S-PORT-007-1", "sort by value, first 20 rows => same 20 rows", async () => {
  const screen = await fresh();
  await head(screen, "value").click();
  const down = (await rows(screen, 3)).map((r) => r[1]);
  await head(screen, "value").click();
  return { down, up: (await rows(screen, 20)).map((r) => [r[0], r[1]]) };
}, { down: ["1999", "1998", "1997"], up: Array.from({ length: 20 }, (_, v) => [`n${of(v)}`, String(v)]) });
await cases.same("S-PORT-007-1", "a date, nothing, a large number and an object look as before", async () => (await rows(await fresh(), 2, 0)).map((r) => r.slice(2)), [["0", "2026-01-01 00:00:00", '{"a":0}', 'x, "y"'], ["1000000000000000", "null", '{"a":1}', "z"]]);
await cases.same("S-PORT-007-1", "a filter leaves the rows that hold the text; none left; cleared", async () => {
  const screen = await fresh();
  const search = screen.page.getByPlaceholder("Search all columns...");
  await search.fill("N199");
  await screen.page.waitForFunction(() => document.querySelectorAll("tbody tr[data-index]").length === 11);
  const found = (await rows(screen, 20)).map((r) => r[0]);
  await search.fill("nowhere");
  const none = await screen.says("No results match your filters.");
  await screen.page.getByRole("button", { name: "Clear Filters" }).click();
  await cell(screen, 0, 0).waitFor();
  return [found, none];
}, [["n199", ...Array.from({ length: 10 }, (_, i) => `n${1990 + i}`)], true]);
await cases.same("S-PORT-007-1", "scrolled to the end: the last row, few rows on the page, the head stays", async () => {
  const screen = await fresh();
  await screen.page.locator("table").evaluate((t) => { let p = t; while (p && getComputedStyle(p).overflowY !== "auto") p = p.parentElement; p.scrollTop = p.scrollHeight; });
  await screen.page.locator('tr[data-index="1999"]').waitFor();
  const count = await screen.page.locator("tbody tr[data-index]").count();
  return [await cell(screen, 1999, 0).innerText(), count > 10 && count < 80, await head(screen, "name").isVisible()];
}, ["n1999", true, true]);
await cases.same("S-PORT-007-1", "2 x 3 cells selected with Shift and copied; Escape; all with Ctrl+A", async () => {
  const screen = await fresh();
  await cell(screen, 0, 0).click();
  await cell(screen, 1, 1).click({ modifiers: ["Shift"] });
  const said = await screen.says("4 cells selected");
  await screen.page.keyboard.press("Control+c");
  await screen.says("Copied 4 cells to clipboard");
  const copied = await clipboard(screen);
  await screen.page.waitForTimeout(150);
  await screen.page.keyboard.press("Escape");
  await screen.page.getByText("4 cells selected").waitFor({ state: "detached" });
  await screen.page.keyboard.press("Control+a");
  return [said, copied, await screen.says("12000 cells selected")];
}, [true, "n0\t0\nn1\t1919", true]);
await cases.same("S-PORT-007-1", "dragging selects, the menu of the right button selects a row and a column", async () => {
  const screen = await fresh();
  const [a, b] = [await cell(screen, 1, 0).boundingBox(), await cell(screen, 3, 1).boundingBox()];
  await screen.page.mouse.move(a.x + 5, a.y + 5);
  await screen.page.mouse.down();
  await screen.page.mouse.move(b.x + 5, b.y + 5, { steps: 6 });
  await screen.page.mouse.up();
  const dragged = await screen.says("6 cells selected");
  await cell(screen, 2, 0).click({ button: "right" });
  await screen.page.getByText("Select Row", { exact: true }).click();
  const row = await screen.says("6 cells selected");
  await cell(screen, 2, 1).click({ button: "right" });
  await screen.page.getByText("Select Column", { exact: true }).click();
  return [dragged, row, await screen.says("2000 cells selected")];
}, [true, true, true]);
await cases.same("S-PORT-007-1", "a column switched off, numbers of rows, 25 rows a page", async () => {
  const screen = await fresh();
  await screen.page.getByRole("button", { name: "Columns" }).click();
  await screen.page.locator(".column-selector-panel").getByText("value", { exact: true }).click();
  await screen.page.keyboard.press("Escape");
  await screen.page.getByRole("button", { name: "View" }).click();
  await screen.page.locator(".spreadsheet-options-panel").getByText(/row numbers/i).click();
  await screen.page.getByTitle("Rows per page").selectOption("25");
  const pages = await screen.says("Page 1 of 80");
  await screen.page.getByTitle("Next page").click();
  await screen.says("Page 2 of 80");
  return [pages, (await rows(screen, 1))[0].slice(0, 3)];
}, [true, ["26", "n25", "25000000000000000"]]);
await cases.same("S-PORT-007-1", "a double click opens the value, Stats opens the numbers of the columns", async () => {
  const screen = await fresh();
  await cell(screen, 5, 0).dblclick();
  const opened = (await screen.page.getByText("n5", { exact: true }).count()) > 1;
  const other = await fresh();
  const before = (await other.text()).length;
  await other.page.getByRole("button", { name: "Stats" }).click();
  await other.page.waitForFunction((n) => document.body.innerText.replace(/\s+/g, " ").length > n + 100, before);
  return opened;
}, true);
/** The file that an entry of the menu saves, as [ending of its name, text]. */
const saved = async (screen, entry) => {
  await screen.page.getByRole("button", { name: "Export" }).click();
  const [file] = await Promise.all([screen.page.waitForEvent("download"), screen.page.getByRole("menuitem", { name: entry }).click()]);
  return [file.suggestedFilename().split(".").pop(), readFileSync(await file.path(), "utf8")];
};
await cases.same("S-PORT-007-1", "saved as CSV and as JSON: what the filter leaves", async () => {
  const screen = await fresh();
  await screen.page.getByPlaceholder("Search all columns...").fill("x, ");
  await screen.page.waitForFunction(() => document.querySelectorAll("tbody tr[data-index]").length === 1);
  const [csv, content] = await saved(screen, "Export as CSV");
  const [json, all] = await saved(screen, "Export as JSON");
  return [csv, content, json, JSON.parse(all)];
}, ["csv", 'name,value,big,day,more,with, comma\nn0,0,"0","2026-01-01 00:00:00","{""a"":0}","x, ""y"""', "json", [{ name: "n0", value: 0, big: "0", day: "2026-01-01T00:00:00.000Z", more: { a: 0 }, "with, comma": 'x, "y"' }]]);
await cases.same("S-PORT-007-1", "the menu offers the same four ways", async () => {
  const screen = await fresh();
  await screen.page.getByRole("button", { name: "Export" }).click();
  return (await screen.page.getByRole("menuitem").allInnerTexts()).map(plain);
}, ["Export as CSV", "Export as JSON", "Export as Excel (XLSX)", "Export as Parquet"]);
await cases.same("S-PORT-007-1", "nothing to show", async () => {
  const screen = await mount({ entry: `import { createRoot } from "react-dom/client"; import Table from "@/components/table/DuckUItable"; createRoot(document.getElementById("root")!).render(<Table data={[]} />);` });
  return screen.says("No data available.");
}, true);
await cases.same("S-PORT-007-1", "the table is put together from its parts", () => ["TableHead", "TableRows", "TablePanels", "TableMenu"].filter((part) => !new RegExp(`from "(\\./|@/components/table/)${part}"`).test(text("DuckUItable.tsx"))), []);
await cases.same("S-PORT-007-1", "saving and copying are written once, each in its part", () => {
  const holds = (sign) => FILES.filter((name) => sign.test(text(name) ?? "")).map((name) => `${name} ${text(name).match(new RegExp(sign.source, "g")).length}`);
  return { excel: holds(/import\("(exceljs|write-excel-file)[^"]*"\)/), parquet: holds(/FORMAT '?parquet/), clipboard: holds(/clipboard\.write/) };
}, { excel: ["exportFiles.ts 1"], parquet: ["exportFiles.ts 1"], clipboard: ["TableRows.tsx 1"] });

await cases.same("S-PORT-007-2", "longest => 500 or fewer", () => {
  const lines = FILES.map((name) => [name, text(name)?.trimEnd().split("\n").length]);
  return lines.filter(([, count]) => count === undefined || count > 500).map(([name, count]) => `${name}: ${count ?? "missing"}`);
}, []);

await cases.end();
