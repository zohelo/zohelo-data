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
import { barriers, Cases, once, plain } from "../browser.mjs";
import { explorer, grid, loads, number, soon, value, VOIVODESHIPS } from "../explorer.mjs";

const PROVES = ["portal/app/src/explorer/table/Layout.tsx", "portal/app/src/explorer/table/turn.ts", "portal/app/src/explorer/table/Table.tsx"];

const cases = new Cases();
const first = once(() => explorer("table/page", { visit: "/explorer/m/births" }));
const visit = async () => {
  const screen = await (await first()).again();
  await grid(screen);
  return screen;
};
const box = (screen, name) => screen.page.getByRole("group", { name, exact: true });
const inside = async (screen, name) => (await box(screen, name).getByRole("button").allInnerTexts()).map(plain);
const drag = async (screen, name, to) => {
  const [from, at] = [await screen.page.getByRole("button", { name, exact: true }).boundingBox(), await box(screen, to).boundingBox()];
  const { mouse } = screen.page;
  await mouse.move(from.x + from.width / 2, from.y + from.height / 2);
  await mouse.down();
  await mouse.move(from.x + from.width / 2 + 12, from.y + from.height / 2, { steps: 4 });
  await mouse.move(at.x + at.width - 8, at.y + at.height / 2, { steps: 12 });
  await screen.page.waitForTimeout(100);
  await mouse.up();
  await soon(async () => (await inside(screen, to)).includes(name), true);
};
const keys = async (screen, name, ...pressed) => {
  await screen.page.getByRole("button", { name, exact: true }).focus();
  for (const key of ["Space", ...pressed, "Space"]) {
    await screen.page.keyboard.press(key);
    await screen.page.waitForTimeout(60);
  }
};
/** The numbers by area and year, whichever way the table stands. */
const numbers = async (screen, turned) => {
  const { head, rows } = await grid(screen);
  const names = head.at(-1).slice(-rows[0].cells.length);
  return rows.flatMap((r) => r.cells.map((cell, n) => (turned ? `${names[n]} ${r.heads.at(-1)} ${number(cell)}` : `${r.heads.at(-1)} ${names[n]} ${number(cell)}`))).sort();
};
const size = async (screen) => {
  const { rows } = await grid(screen);
  return `${rows.length} x ${rows[0].cells.length}`;
};

await cases.same("S-EXPL-008-1", "17 x 10 => 10 x 17, same 170 numbers", async () => {
  const screen = await visit();
  const [before, old] = [await size(screen), await numbers(screen)];
  await drag(screen, "Year", "Rows");
  await drag(screen, "Area", "Columns");
  const after = await soon(() => size(screen), "10 x 17");
  const now = await numbers(screen, true);
  const same = now.filter((n, i) => n === old[i]).length;
  return [`${before} => ${after}, same ${same} numbers`, await inside(screen, "Rows"), await inside(screen, "Columns"), (await loads(screen)).length];
}, ["17 x 10 => 10 x 17, same 170 numbers", ["Year"], ["Area"], 1]);

await cases.same("S-EXPL-008-2", 'Space, arrow, Space => "Year moved to rows"', async () => {
  const screen = await visit();
  await keys(screen, "Year", "ArrowLeft");
  const said = await soon(async () => (await screen.page.locator("[aria-live]").allTextContents()).map(plain).some((t) => t.includes("Year moved to rows")), true);
  const between = await soon(() => size(screen), "170 x 1");
  await keys(screen, "Area", "ArrowRight");
  return [said, between, await soon(() => size(screen), "10 x 17"), await inside(screen, "Rows"), await inside(screen, "Columns")];
}, [true, "170 x 1", "10 x 17", ["Year"], ["Area"]]);
await cases.same("S-EXPL-008-2", "the buttons are reached with Tab, Escape puts a part back", async () => {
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
  return [`${groups.length} groups of ${rows.length / groups.length}`, new Set(groups.map(plain)).size === VOIVODESHIPS.length, rows.slice(0, 4).map((r) => r.heads.at(-1)).sort(), right, await inside(screen, "Rows")];
}, ["16 groups of 2", true, ["men", "men", "women", "women"], true, ["Area", "Sex"]]);
await cases.same("S-EXPL-008-1", "everyone can use it: no barrier that a script finds", async () => barriers(await visit(), 360), []);
await cases.end();
