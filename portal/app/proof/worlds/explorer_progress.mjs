/*
What the checks of EXPL-016 and its other parts build: the given data and how a page is read.

Written by the architect before the code; it holds no case itself.
*/

import { once, plain } from "../browser.mjs";
import { explorer, grid, loads, soon } from "../explorer.mjs";
export const first = once(() => explorer("table/page", { visit: "/explorer/m/births" }));
/** The first table is there; the next load does what `next` says. */
export const loading = async (next) => {
  let special = {};
  const screen = await (await first()).again({ special: () => special, now: "2026-12-27T14:47:00+01:00" });
  await grid(screen);
  special = next;
  const part = screen.page.getByRole("region", { name: "What to show" });
  const areas = part.getByRole("group", { name: "Areas", exact: true });
  if (await part.getByRole("button", { name: /^Areas: / }).count()) {
    await part.getByRole("button", { name: /^Areas: / }).click();
    await areas.getByRole("checkbox", { name: "Poland" }).uncheck();
    await part.getByRole("button", { name: "Show", exact: true }).click();
  } else await screen.page.reload();
  await soon(async () => (await loads(screen)).length > 0 && (await screen.page.evaluate(() => typeof window.share)), "function");
  return { ...screen, next: (now) => (special = now), chosen: async () => plain(await part.innerText()).includes("16 chosen") };
};
export const seen = async (screen, words) => (await screen.text()).includes(words);
