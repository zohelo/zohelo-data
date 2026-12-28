/*
What the checks of EXPL-007 and its other parts build: the given data and how a page is read.

Written by the architect before the code; it holds no case itself.
*/

import { once } from "../browser.mjs";
import { explorer, grid, lake } from "../explorer.mjs";

export const men = lake({ births: { limits: { "sex=M": ["2015", "2025"] } } });
export const first = once(() => explorer("table/page", { visit: "/explorer/m/births", files: men }));
export const visit = async (more = {}) => {
  const screen = await (await first()).again(more);
  await grid(screen);
  return screen;
};
export const part = (screen) => screen.page.getByRole("region", { name: "What to show" });
export const button = (screen, name) => part(screen).getByRole("button", { name, exact: typeof name === "string" });
/** Opens a part when it is closed. */
export const group = async (screen, name) => {
  const found = part(screen).getByRole("group", { name, exact: true });
  if (!(await found.count())) await button(screen, new RegExp(`^${name}: `)).click();
  return found;
};
export const tick = async (screen, name, ...choices) => {
  const place = await group(screen, name);
  await place.getByRole("button", { name: "Choose none" }).click();
  for (const choice of choices) await place.getByRole("checkbox", { name: choice }).check();
};
export const show = (screen) => button(screen, "Show").click();
