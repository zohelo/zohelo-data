/*
Scenario check of EXPL-034: rows and columns by dragging or by keys.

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
import { Cases } from "../browser.mjs";
import { loads, soon } from "../explorer.mjs";
import { drag, inside, numbers, size, visit } from '../worlds/explorer_layout.mjs';

const PROVES = ["portal/app/src/explorer/table/Layout.tsx", "portal/app/src/explorer/table/turn.ts", "portal/app/src/explorer/table/Table.tsx"];

const cases = new Cases();

await cases.same("S-EXPL-034-1", "17 x 10 => 10 x 17, same 170 numbers", async () => {
  const screen = await visit();
  const [before, old] = [await size(screen), await numbers(screen)];
  await drag(screen, "Year", "Rows");
  await drag(screen, "Area", "Columns");
  const after = await soon(() => size(screen), "10 x 17");
  const now = await numbers(screen, true);
  const same = now.filter((n, i) => n === old[i]).length;
  return [`${before} => ${after}, same ${same} numbers`, await inside(screen, "Rows"), await inside(screen, "Columns"), (await loads(screen)).length];
}, ["17 x 10 => 10 x 17, same 170 numbers", ["Year"], ["Area"], 1]);

await cases.end();
