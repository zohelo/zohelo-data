/*
What the checks of PORT-028 and its other parts build: the given data and how a page is read.

Written by the architect before the code; it holds no case itself.
*/

import { once, portal } from "../browser.mjs";
export const PLACES = { Health: "/", Explorer: "/explorer", Topics: "/topics", Files: "/sql", SQL: "/sql" };
export const FORM = "https://github.com/zohelo/zohelo-data/issues/new?template=1-problem.yml";
export const first = once(() => portal({ visit: "/guide" }));
export const at = async (visit) => (await first()).again({ visit });
export const guide = once(async () => {
  const screen = await at("/guide");
  await screen.page.getByRole("heading", { level: 2, name: "SQL", exact: true }).waitFor();
  return screen;
});
export const part = async (name) => (await guide()).page.getByRole("region", { name, exact: true });
