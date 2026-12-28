/*
What the checks of EXPL-010 and its other parts build: the given data and how a page is read.

Written by the architect before the code; it holds no case itself.
*/

import { once, plain } from "../browser.mjs";
import { explorer, grid, value, VOIVODESHIPS } from "../explorer.mjs";
export const first = once(() => explorer("table/page", { visit: "/explorer/m/births" }));
export const visit = async (id = "births", values = {}) => {
  const screen = await (await first()).again({ visit: `/explorer/m/${id}`, special: { values } });
  await grid(screen);
  return screen;
};
export const at = (area, year) => `births|${area}|${year}|sex=_T`;
export const codes = async (screen) => (await screen.page.getByRole("list", { name: "Codes" }).getByRole("listitem").allInnerTexts()).map(plain);
export const press = (screen) => screen.page.getByRole("button", { name: "Total", exact: true }).click();
export const total = async (screen) => {
  const row = (await grid(screen)).rows.at(-1);
  return row.heads.at(-1) === "Total" ? row.cells.at(-1) : `last row: ${row.heads.at(-1)}`;
};
export const sum = (left = []) => VOIVODESHIPS.filter((a) => !left.includes(a.key)).reduce((all, a) => all + value("births", a.key, "2025", "sex=_T"), 0);
