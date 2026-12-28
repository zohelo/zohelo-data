/*
What the checks of EXPL-009 and its other parts build: the given data and how a page is read.

Written by the architect before the code; it holds no case itself.
*/

import { once } from "../browser.mjs";
import { explorer, grid, lake, line, LINES } from "../explorer.mjs";

export const more = Array.from({ length: 11 }, (_, n) => line(`extra${n}`, { name_en: `Extra ${n}.`, unit: `unit ${n}` }));
export const first = once(() => explorer("table/page", { visit: "/explorer/m/wages", files: lake({}, [...LINES, ...more]) }));
export const visit = async (how) => {
  const screen = await (await first()).again(how);
  await grid(screen);
  return screen;
};
export const part = (screen) => screen.page.getByRole("region", { name: "What to show" });
export const dialog = (screen) => screen.page.getByRole("dialog", { name: "Add a measure" });
export const add = async (screen, name) => {
  await part(screen).getByRole("button", { name: "Add a measure" }).click();
  await dialog(screen).getByRole("searchbox", { name: "Find a measure" }).fill(name);
  await dialog(screen).getByRole("button", { name, exact: true }).click();
};
export const show = (screen) => part(screen).getByRole("button", { name: "Show", exact: true }).click();
export const heads = async (screen) => (await grid(screen)).head.flat();
