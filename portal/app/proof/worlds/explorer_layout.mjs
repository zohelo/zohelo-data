/*
What the checks of EXPL-008 and its other parts build: the given data and how a page is read.

Written by the architect before the code; it holds no case itself.
*/

import { once, plain } from "../browser.mjs";
import { explorer, grid, number, soon } from "../explorer.mjs";
export const first = once(() => explorer("table/page", { visit: "/explorer/m/births" }));
export const visit = async () => {
  const screen = await (await first()).again();
  await grid(screen);
  return screen;
};
export const box = (screen, name) => screen.page.getByRole("group", { name, exact: true });
export const inside = async (screen, name) => (await box(screen, name).getByRole("button").allInnerTexts()).map(plain);
export const drag = async (screen, name, to) => {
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
export const keys = async (screen, name, ...pressed) => {
  await screen.page.getByRole("button", { name, exact: true }).focus();
  for (const key of ["Space", ...pressed, "Space"]) {
    await screen.page.keyboard.press(key);
    await screen.page.waitForTimeout(60);
  }
};
/** The numbers by area and year, whichever way the table stands. */
export const numbers = async (screen, turned) => {
  const { head, rows } = await grid(screen);
  const names = head.at(-1).slice(-rows[0].cells.length);
  return rows.flatMap((r) => r.cells.map((cell, n) => (turned ? `${names[n]} ${r.heads.at(-1)} ${number(cell)}` : `${r.heads.at(-1)} ${names[n]} ${number(cell)}`))).sort();
};
export const size = async (screen) => {
  const { rows } = await grid(screen);
  return `${rows.length} x ${rows[0].cells.length}`;
};
