/*
What the checks of EXPL-006 and its other parts build: the given data and how a page is read.

Written by the architect before the code; it holds no case itself.
*/

import { once } from "../browser.mjs";
import { explorer, grid } from "../explorer.mjs";
export const first = once(() => explorer("table/page", { visit: "/explorer/m/births" }));
export const visit = async (id, more = {}) => (await first()).again({ visit: `/explorer/m/${encodeURIComponent(id)}`, ...more });
export const size = async (screen) => {
  const { rows } = await grid(screen);
  return `${rows.length} rows, ${rows[0].cells.length} columns`;
};
export const names = async (screen) => (await grid(screen)).rows.map((r) => r.heads.at(-1));
