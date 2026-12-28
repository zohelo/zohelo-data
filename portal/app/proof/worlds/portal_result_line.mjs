/*
What the checks of PORT-008 and its other parts build: the given data and how a page is read.

Written by the architect before the code; it holds no case itself.
*/

import { mount, once, plain } from "../browser.mjs";

export const start = (body) => `
  import { createRoot } from "react-dom/client";
  import { BrowserRouter } from "react-router";
  import { ThemeProvider } from "@/components/theme/theme-provider";
  ${body.imports}
  createRoot(document.getElementById("root")!).render(<BrowserRouter><ThemeProvider defaultTheme="light" storageKey="vite-ui-theme">${body.shows}</ThemeProvider></BrowserRouter>);`;

export const result = `const result = (rows, columns, more = {}) => ({ columns: Array.from({ length: columns }, (_, i) => "c" + i), columnTypes: [], data: Array.from({ length: Math.min(rows, 50) }, (_, i) => Object.fromEntries(Array.from({ length: columns }, (_, c) => ["c" + c, i]))), rowCount: rows, durationMs: 800, ...more });`;
export const lines = once(() =>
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
export const line = async (id) => plain(await (await lines()).page.locator(`#${id}`).getByRole("status").innerText());

/** The workspace with one tab in a state, and an engine that answers the count. */
export const tab = once(() =>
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
export const state = async (is) => {
  const screen = await (await tab()).again({ visit: `/?is=${is}` });
  await screen.page.getByRole("status").filter({ hasText: /Done|Running|failed/ }).first().waitFor();
  return screen;
};
export const under = async (is) => plain(await (await state(is)).page.getByRole("status").filter({ hasText: /Done|Running|failed/ }).first().innerText());

export const table = once(() =>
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
export const column = async (screen, place, count = 3) => screen.page.locator("tbody tr[data-index]").evaluateAll((all, [p, c]) => all.slice(0, c).map((tr) => tr.cells[p].innerText.trim()), [place, count]);
/** "left" or "right": which border of its cell the text is nearer to. */
export const side = async (screen, where, place) => screen.page.locator(where).nth(place).evaluate((box) => {
  const walk = document.createTreeWalker(box, NodeFilter.SHOW_TEXT);
  while (walk.nextNode() && !walk.currentNode.data.trim());
  const range = document.createRange();
  range.selectNodeContents(walk.currentNode);
  const [text, all] = [range.getBoundingClientRect(), box.getBoundingClientRect()];
  return text.left - all.left < all.right - text.right ? "left" : "right";
});
export const sums = async (screen, name) => {
  await screen.page.getByRole("button", { name: `Sum, average and count of ${name}`, exact: true }).click();
  return screen.page.getByText(/^sum .*count \d+$/).allInnerTexts();
};
