/*
What the checks of EXPL-005 and its other parts build: the given data and how a page is read.

Written by the architect before the code; it holds no case itself.
*/

import { mount, once, plain } from "../browser.mjs";
import { lake } from "../explorer.mjs";
export const first = once(() => mount({ page: "src/explorer/list/page.tsx", visit: "/explorer", files: lake() }));
export const NAMES = { registered_unemployment_rate: "Registered unemployment rate", births: "Births", wages: "Wages" };
export const part = (screen, id) => screen.page.getByRole("region", { name: NAMES[id], exact: true });
export const click = (screen, id) => screen.page.getByRole("button", { name: NAMES[id], exact: true }).click();
export const opened = async (id, files = lake()) => {
  const screen = await (await first()).again({ files });
  await click(screen, id);
  await part(screen, id).waitFor();
  return screen;
};
export const facts = async (place) => {
  await place.locator("dd").first().waitFor();
  const [names, texts] = [await place.locator("dt").allInnerTexts(), await place.locator("dd").allInnerTexts()];
  return Object.fromEntries(names.map((name, n) => [plain(name), plain(texts[n])]));
};
