/*
Scenario check of EXPL-008: rows and columns by dragging or by keys.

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
import { Cases, plain } from "../browser.mjs";
import { grid, number, soon, value, VOIVODESHIPS } from "../explorer.mjs";
import { inside, size, visit } from '../worlds/explorer_layout.mjs';

const PROVES = ["portal/app/src/explorer/table/turn.ts", "portal/app/src/explorer/table/Table.tsx", "portal/app/src/explorer/table/Layout.tsx"];

const cases = new Cases();

await cases.same("S-EXPL-008-3", "voivodeship, sex => 16 groups of 2", async () => {
  const screen = await visit();
  const part = screen.page.getByRole("region", { name: "What to show" });
  const choose = async (name, ...wanted) => {
    await part.getByRole("button", { name: new RegExp(`^${name}: `) }).click();
    const place = part.getByRole("group", { name, exact: true });
    for (const [choice, on] of wanted) await place.getByRole("checkbox", { name: choice }).setChecked(on);
  };
  await choose("Areas", ["Poland", false]);
  await choose("Sex", ["total", false], ["women", true], [/^men/, true]);
  await part.getByRole("button", { name: "Show", exact: true }).click();
  await soon(() => size(screen), "32 x 10");
  const groups = await screen.page.locator("tbody th[rowspan='2']").allInnerTexts();
  const { rows } = await grid(screen);
  const right = number(rows[0].cells[9]) === value("births", "TERC:02", "2025", rows[0].heads.at(-1) === "men" ? "sex=M" : "sex=F");
  return [`${groups.length} groups of ${rows.length / groups.length}`, new Set(groups.map(plain)).size === VOIVODESHIPS.length, rows.slice(0, 4).map((r) => r.heads.at(-1)).sort(), right];
}, ["16 groups of 2", true, ["men", "men", "women", "women"], true]);
await cases.end();
