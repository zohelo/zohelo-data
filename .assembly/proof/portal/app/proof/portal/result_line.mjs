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
import { Cases, mount, once, plain } from "../browser.mjs";

const PROVES = ["portal/app/src/components/table/*", "portal/app/src/components/workspace/SqlTab.tsx"];

const start = (body) => `
  import { createRoot } from "react-dom/client";
  import { BrowserRouter } from "react-router";
  import { ThemeProvider } from "@/components/theme/theme-provider";
  ${body.imports}
  createRoot(document.getElementById("root")!).render(<BrowserRouter><ThemeProvider defaultTheme="light" storageKey="vite-ui-theme">${body.shows}</ThemeProvider></BrowserRouter>);`;

const result = `const result = (rows, columns, more = {}) => ({ columns: Array.from({ length: columns }, (_, i) => "c" + i), columnTypes: [], data: Array.from({ length: Math.min(rows, 50) }, (_, i) => Object.fromEntries(Array.from({ length: columns }, (_, c) => ["c" + c, i]))), rowCount: rows, durationMs: 800, ...more });`;

const cases = new Cases();
const lines = once(() =>
  mount({
    entry: start({
      imports: `import Line from "@/components/table/ResultLine"; ${result}`,
      shows: `
        <div id="done"><Line result={result(1234, 5)} /></div>
        <div id="one"><Line result={result(1, 1, { durationMs: 12 })} /></div>
        <div id="kept"><Line result={result(3, 2, { durationMs: undefined })} /></div>
        <div id="cut"><Line result={result(100000, 5, { truncated: true })} total={2000000} /></div>
        <div id="open"><Line result={result(100000, 5, { truncated: true })} /></div>
        <div id="none"><Line result={result(0, 5)} /></div>
        <div id="runs"><Line running={{ rows: 1500, elapsedMs: 1240 }} /></div>
        <div id="fault"><Line result={result(0, 0, { error: "no such table" })} /></div>`,
    }),
  })
);
const line = async (id) => plain(await (await lines()).page.locator(`#${id}`).getByRole("status").innerText());

await cases.same("S-PORT-008-1", '1,234 x 5, 0.8 s => "Done in 0.8 s, 1,234 rows, 5 columns"', () => line("done"), "Done in 0.8 s, 1,234 rows, 5 columns");
await cases.same("S-PORT-008-1", "one row in 12 ms, and a result kept without its time", async () => [await line("one"), await line("kept")], ["Done in under 0.1 s, 1 row, 1 column", "Done, 3 rows, 2 columns"]);
await cases.same("S-PORT-008-2", '2,000,000 rows => "Cut at row 100,000 of 2,000,000"', async () => [(await line("cut")).includes("Cut at row 100,000 of 2,000,000"), /Cut at row 100,000$/.test(await line("open"))], [true, true]);

/** The workspace with one tab in a state, and an engine that answers the count. */
const tab = once(() =>
  mount({
    entry: start({
      imports: `
        import SqlTab from "@/components/workspace/SqlTab";
        import { useDuckStore } from "@/store";
        ${result}
        const kind = new URLSearchParams(location.search).get("is");
        window.asked = [];
        useDuckStore.setState({
          tabs: [{ id: "t", title: "Query", type: "sql", content: "select * from big", result: { done: result(1234, 5), cut: result(100000, 5, { truncated: true }), lost: result(100000, 5, { truncated: true }), none: result(0, 5), failed: result(0, 0, { error: "Table big does not exist" }) }[kind] ?? null }],
          executingTabs: kind === "running" ? { t: true } : {},
          queryProgress: kind === "running" ? { t: { rows: 500, batches: 1, elapsedMs: 1200, columns: ["c0"] } } : {},
          executeQuery: async (sql, id) => { window.asked.push([sql, id ?? ""]); if (kind === "lost") throw new Error("out of memory"); return { columns: ["total"], columnTypes: ["BIGINT"], data: [{ total: 2000000n }], rowCount: 1 }; },
        });`,
      shows: `<div style={{ height: 700 }}><SqlTab tabId="t" /></div>`,
    }),
  })
);
const state = async (is) => {
  const screen = await (await tab()).again({ visit: `/?is=${is}` });
  await screen.page.getByRole("status").filter({ hasText: /Done|Running|failed/ }).first().waitFor();
  return screen;
};
const under = async (is) => plain(await (await state(is)).page.getByRole("status").filter({ hasText: /Done|Running|failed/ }).first().innerText());
await cases.same("S-PORT-008-1", "the workspace shows the line under a result", () => under("done"), "Done in 0.8 s, 1,234 rows, 5 columns");
await cases.same("S-PORT-008-2", "the workspace counts the whole result once and says where it was cut", async () => {
  const screen = await state("cut");
  const says = await screen.says("Cut at row 100,000 of 2,000,000");
  const asked = await screen.page.evaluate(() => window.asked);
  return [says, asked.length, asked[0]?.[1], /^select count\(\*\) as total from \(\s*select \* from big\s*\)/i.test(asked[0]?.[0]), (await screen.text()).includes("Showing the first")];
}, [true, 1, "", true, false]);
await cases.same("S-PORT-008-2", "the count fails: cut without the total; no count when nothing was cut", async () => {
  const lost = await state("lost");
  const text = await lost.says("Cut at row 100,000");
  return [text, (await lost.text()).includes("Cut at row 100,000 of"), await (await state("done")).page.evaluate(() => window.asked.length)];
}, [true, false, 0]);
await cases.same("S-PORT-008-3", '0 rows => "The query returned no rows"', async () => {
  const screen = await state("none");
  const text = await screen.text();
  return [text.includes("The query returned no rows"), text.includes("No data available."), (await line("none")).includes("Done in 0.8 s")];
}, [true, false, true]);
await cases.same("S-PORT-008-3", "running and failed look different", async () => {
  const failed = await state("failed");
  return [await line("runs"), await under("running"), await line("fault"), await under("failed"), (await failed.text()).includes("Table big does not exist")];
}, ["Running for 1.2 s, 1,500 rows so far", "Running for 1.2 s, 500 rows so far", "The query failed", "The query failed", true]);

const table = once(() =>
  mount({
    entry: start({
      imports: `import Table from "@/components/table/DuckUItable";
        const rows = [
          { name: "a", price: 1.5, small: 0.0000001, count: 1n, mixed: 1, empty: null, long: 0.1 + 0.2 },
          { name: "b", price: 10.25, small: 2, count: 2n, mixed: "x", empty: null, long: 1 },
          { name: "c", price: null, small: 3, count: 3n, mixed: 2, empty: null, long: 2 },
          ...Array.from({ length: 60 }, (_, i) => ({ name: "z" + i, price: null, small: 1, count: null, mixed: "y", empty: null, long: 3 })),
        ];`,
      shows: `<div style={{ height: 600 }}><Table data={rows} /></div>`,
    }),
  })
);
const column = async (screen, place, count = 3) => screen.page.locator("tbody tr[data-index]").evaluateAll((all, [p, c]) => all.slice(0, c).map((tr) => tr.cells[p].innerText.trim()), [place, count]);
/** "left" or "right": which border of its cell the text is nearer to. */
const side = async (screen, where, place) => screen.page.locator(where).nth(place).evaluate((box) => {
  const walk = document.createTreeWalker(box, NodeFilter.SHOW_TEXT);
  while (walk.nextNode() && !walk.currentNode.data.trim());
  const range = document.createRange();
  range.selectNodeContents(walk.currentNode);
  const [text, all] = [range.getBoundingClientRect(), box.getBoundingClientRect()];
  return text.left - all.left < all.right - text.right ? "left" : "right";
});
await cases.same("S-PORT-008-4", "1.5 and 10.25 => right, 1.50 and 10.25", async () => {
  const screen = await table();
  await screen.page.locator("tbody td").first().waitFor();
  const cells = await column(screen, 1);
  return `${await side(screen, "tbody tr[data-index='0'] td", 1)}, ${cells[0]} and ${cells[1]}`;
}, "right, 1.50 and 10.25");
await cases.same("S-PORT-008-4", "text and mixed columns stay left, whole numbers stand right, the head goes along", async () => {
  const screen = await table();
  const cells = [];
  for (const place of [0, 3, 4]) cells.push(await side(screen, "tbody tr[data-index='0'] td", place));
  return [cells, await side(screen, "thead th", 0), await side(screen, "thead th", 1), await column(screen, 3)];
}, [["left", "right", "left"], "left", "right", ["1", "2", "3"]]);
await cases.same("S-PORT-008-4", "at most 6 decimals, never a 0 that is none, the tooltip keeps the whole value", async () => {
  const screen = await table();
  return [await column(screen, 6), Number((await column(screen, 2))[0]), (await column(screen, 2))[1], await screen.page.locator("tbody tr[data-index='0'] td").nth(6).locator("[title]").first().getAttribute("title")];
}, [["0.300000", "1.000000", "2.000000"], 1e-7, "2.000000", "0.30000000000000004"]);
const sums = async (screen, name) => {
  await screen.page.getByRole("button", { name: `Sum, average and count of ${name}`, exact: true }).click();
  return screen.page.getByText(/^sum .*count \d+$/).allInnerTexts();
};
await cases.same("S-PORT-008-5", "1, 2, 3 => sum 6, average 2, count 3", async () => (await sums(await table(), "count")).join(), "sum 6, average 2, count 3");
await cases.same("S-PORT-008-5", "decimals, and the place is under the column", async () => {
  const screen = await table();
  const all = await sums(screen, "price");
  const [under, head] = [await screen.page.getByText("sum 11.75, average 5.875, count 2").boundingBox(), await screen.page.locator("thead th").nth(1).boundingBox()];
  return [all.sort(), under.x + under.width > head.x && under.x < head.x + head.width, under.y > head.y];
}, [["sum 11.75, average 5.875, count 2", "sum 6, average 2, count 3"], true, true]);
await cases.same("S-PORT-008-5", "text and empty columns have no button; the filter counts", async () => {
  const screen = await (await table()).again();
  await screen.page.locator("tbody td").first().waitFor();
  const none = [];
  for (const name of ["name", "mixed", "empty"]) none.push(await screen.page.getByRole("button", { name: `Sum, average and count of ${name}` }).count());
  await screen.page.getByPlaceholder("Search all columns...").fill("10.25");
  await screen.page.waitForFunction(() => document.querySelectorAll("tbody tr[data-index]").length === 1);
  return [none, await sums(screen, "price")];
}, [[0, 0, 0], ["sum 10.25, average 10.25, count 1"]]);
await cases.same("S-PORT-008-5", "the head stays in view when the rows are scrolled", async () => {
  const { page } = await table();
  await page.locator("table").evaluate((t) => { let p = t; while (p && getComputedStyle(p).overflowY !== "auto") p = p.parentElement; p.scrollTop = p.scrollHeight; });
  await page.locator('tr[data-index="62"]').waitFor();
  return page.locator("thead").getByText("price", { exact: true }).isVisible();
}, true);

await cases.end();
