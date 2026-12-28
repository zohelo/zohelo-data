/*
Scenario check of EXPL-033: rows and columns by dragging or by keys.

Written by the architect before the code. The parts:

  src/explorer/table/turn.ts     from the values to the table that is seen: which parts stand in rows, which in columns. Without React.
  src/explorer/table/Layout.tsx  two boxes above the table, <div role="group" aria-label="Rows"> to the left and "Columns" to the right. Each part of the table is a button in one of them:
      "Area", the period by how often ("Year", "Quarter", "Month", "Week", "Day"), every breakdown by its name, and "Measure" as soon as there is more than one (EXPL-009).
      At first Area in rows and Year in columns; a breakdown with more than one chosen member stands in rows after Area, others are not shown.
      dragging     with @dnd-kit, as the tabs of the workspace do: a button dropped on a box goes to its end, on another button before it
      keys         Tab to the button, Space takes it, arrow left: to the end of the rows, arrow right: to the end of the columns, up and down: its place in the box,
                   Space puts it down, Escape puts it back. An element with aria-live says "Year moved to rows" ("to columns"), and while it is held "Year taken".
  src/explorer/table/Table.tsx   Parts that stand in one box stand one inside the other: the outer heading once with rowspan (colspan in the columns), each inner heading in every row.
      Without a part in the columns there is one column "Value"; without one in the rows one row "Value". Nothing is loaded when parts move.
*/
import { barriers, Cases, plain } from "../browser.mjs";
import { soon } from "../explorer.mjs";
import { inside, keys, size, visit } from '../worlds/explorer_layout.mjs';

const PROVES = ["portal/app/src/explorer/table/Layout.tsx", "portal/app/src/explorer/table/Table.tsx", "portal/app/src/explorer/table/turn.ts"];

const cases = new Cases();

await cases.same("S-EXPL-033-2", 'Space, arrow, Space => "Year moved to rows"', async () => {
  const screen = await visit();
  await keys(screen, "Year", "ArrowLeft");
  const said = await soon(async () => (await screen.page.locator("[aria-live]").allTextContents()).map(plain).some((t) => t.includes("Year moved to rows")), true);
  const between = await soon(() => size(screen), "170 x 1");
  await keys(screen, "Area", "ArrowRight");
  return [said, between, await soon(() => size(screen), "10 x 17"), await inside(screen, "Rows"), await inside(screen, "Columns")];
}, [true, "170 x 1", "10 x 17", ["Year"], ["Area"]]);
await cases.same("S-EXPL-033-2", "the buttons are reached with Tab, Escape puts a part back", async () => {
  const screen = await visit();
  let reached = false;
  await screen.page.locator("h1").click();
  for (let n = 0; n < 40 && !reached; n++) {
    await screen.page.keyboard.press("Tab");
    reached = await screen.page.evaluate(() => document.activeElement?.innerText.trim() === "Year");
  }
  for (const key of ["Space", "ArrowLeft", "Escape"]) {
    await screen.page.keyboard.press(key);
    await screen.page.waitForTimeout(60);
  }
  return [reached, await soon(() => size(screen), "17 x 10"), await inside(screen, "Columns")];
}, [true, "17 x 10", ["Year"]]);

await cases.same("S-EXPL-033-1", "everyone can use it: no barrier that a script finds", async () => barriers(await visit(), 360), []);
await cases.end();
