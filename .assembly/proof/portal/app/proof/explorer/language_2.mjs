/*
Scenario check of EXPL-045: the switch stands in the common frame.

Written by the architect before the code. The parts:

  src/explorer/Frame.tsx             has the Switch (src/explorer/language/Switch.tsx) and gives its content lang="pl" or lang="en" (useLanguage).
*/
import { barriers, Cases, once } from "../browser.mjs";
import { explorer } from "../explorer.mjs";

const PROVES = ["portal/app/src/explorer/Frame.tsx"];

const cases = new Cases();
const list = once(() => explorer("list/page", { visit: "/explorer" }));
const press = (page, name) => page.getByRole("group", { name: /Language|Język/ }).getByRole("button", { name, exact: true }).click();
await cases.same("S-EXPL-045-4", "Polski => the content is marked as Polish", async () => {
  const { page } = await (await list()).again();
  const marked = async () => [await page.locator("[lang=en]:visible").count(), await page.locator("[lang=pl]:visible").count()].map((n) => n > 0);
  const before = await marked();
  await press(page, "Polski");
  return [before, await marked()];
}, [[true, false], [false, true]]);
await cases.same("S-EXPL-045-1", "everyone can use it: no barrier that a script finds", async () => {
  const screen = await (await list()).again();
  await press(screen.page, "Polski");
  return barriers(screen, 360);
}, []);
await cases.end();
