/*
Scenario check of EXPL-011: at most 400,000 cells.

Written by the architect before the code. The parts:

  src/explorer/table/size.ts      export const LIMIT = 400_000;  export function cells(choice): number, areas times periods times members of every breakdown (1 for a total) times measures;
      export function tooLarge(choice): string, "" up to the limit, else for example "445,860 cells, at most 400,000. With 17 years it fits.": the most periods with which it fits, the word by how
      often (years, quarters, months, weeks, days; "1 year"). When it does not fit even with one period, the same with the areas: "With 1,200 areas it fits."
  src/explorer/table/Choice.tsx   beside "Show": "160 cells" ("1 cell"), changed at once with every change of the choice, in an element with role="status". "Show" with too many loads nothing, says
      this sentence with role="alert", and the old table stays.
*/
import { barriers, Cases, once, plain } from "../browser.mjs";
import { communes, explorer, grid, lake, loads, soon } from "../explorer.mjs";

const PROVES = ["portal/app/src/explorer/table/size.ts", "portal/app/src/explorer/table/Choice.tsx"];

const cases = new Cases();
const first = once(() => explorer("table/page", { visit: "/explorer/m/rural" }));
const visit = async (id, blocks) => {
  const screen = await (await first()).again({ visit: `/explorer/m/${id}`, files: lake(blocks) });
  await grid(screen);
  return screen;
};
const part = (screen) => screen.page.getByRole("region", { name: "What to show" });
const group = async (screen, name) => {
  const found = part(screen).getByRole("group", { name, exact: true });
  if (!(await found.count())) await part(screen).getByRole("button", { name: new RegExp(`^${name}: `) }).click();
  return found;
};
const all = async (screen, ...names) => {
  for (const name of names) await (await group(screen, name)).getByRole("button", { name: "Choose all" }).click();
};
const show = (screen) => part(screen).getByRole("button", { name: "Show", exact: true }).click();
const beside = (screen, words) => soon(async () => (await part(screen).getByRole("status").allInnerTexts()).map(plain).some((t) => t === words), true);

await cases.same("S-EXPL-011-1", '445,860 cells => "445,860 cells, at most 400,000. With 17 years it fits."', async () => {
  const screen = await visit("rural");
  await all(screen, "Areas", "Periods", "Group");
  const seen = await beside(screen, "445,860 cells");
  await show(screen);
  const said = plain(await part(screen).getByRole("alert").innerText());
  await screen.page.waitForTimeout(200);
  return [seen, said, (await loads(screen)).length];
}, [true, "445,860 cells, at most 400,000. With 17 years it fits.", 1]);
await cases.same("S-EXPL-011-2", "400,000 => loaded", async () => {
  const ten = Array.from({ length: 10 }, (_, n) => ({ key: `G${n}`, name_pl: `g ${n}`, name_en: `group ${n}` }));
  const screen = await visit("rural", { rural: { areas: communes(2000), breakdowns: [{ name: "group", name_pl: "Grupa", name_en: "Group", total: "G0", members: ten }], limits: Object.fromEntries(ten.map(({ key }) => [`group=${key}`, ["2025", "2025"]])) } });
  await all(screen, "Areas", "Periods", "Group");
  const seen = await beside(screen, "400,000 cells");
  await show(screen);
  const count = await soon(async () => (await loads(screen)).length, 2);
  return [seen, count === 2 ? "loaded" : `${count} loads`, await part(screen).getByRole("alert").count()];
}, [true, "loaded", 0]);
await cases.same("S-EXPL-011-3", '16 x 10 => "160 cells"', async () => {
  const screen = await visit("births");
  const before = await beside(screen, "170 cells");
  await (await group(screen, "Areas")).getByRole("checkbox", { name: "Poland" }).uncheck();
  const after = await beside(screen, "160 cells");
  await (await group(screen, "Sex")).getByRole("checkbox", { name: "women" }).check();
  return [before, after, await beside(screen, "320 cells"), (await loads(screen)).length];
}, [true, true, true, 1]);
await cases.same("S-EXPL-011-1", "everyone can use it: no barrier that a script finds", async () => barriers(await visit("births")), []);
await cases.end();
