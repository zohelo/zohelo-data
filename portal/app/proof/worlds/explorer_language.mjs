/*
What the checks of EXPL-015 and its other parts build: the given data and how a page is read.

Written by the architect before the code; it holds no case itself.
*/

import { once, plain } from "../browser.mjs";
import { explorer } from "../explorer.mjs";
export const page = { list: once(() => explorer("list/page", { visit: "/explorer" })), table: once(() => explorer("table/page", { visit: "/explorer/m/population" })), compare: once(() => explorer("compare/page", { visit: "/explorer/compare/population" })) };
export const press = (screen, name) => screen.page.getByRole("group", { name: /Language|Język/ }).getByRole("button", { name, exact: true }).click();
export const title = async (screen) => plain(await screen.page.getByRole("heading", { level: 1 }).innerText());
/** Opens a page in Polish. */
export const polish = async (name, how) => {
  const screen = await (await page[name]()).again(how);
  await screen.page.getByRole("heading", { level: 1 }).waitFor();
  await press(screen, "Polski");
  return screen;
};
