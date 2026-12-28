/*
Scenario check of EXPL-038: at most 400,000 cells.

Written by the architect before the code. The parts:

  src/explorer/table/size.ts      export const LIMIT = 400_000;  export function cells(choice): number, areas times periods times members of every breakdown (1 for a total) times measures;
      export function tooLarge(choice): string, "" up to the limit, else for example "445,860 cells, at most 400,000. With 17 years it fits.": the most periods with which it fits, the word by how
      often (years, quarters, months, weeks, days; "1 year"). When it does not fit even with one period, the same with the areas: "With 1,200 areas it fits."
  src/explorer/table/Choice.tsx   beside "Show": "160 cells" ("1 cell"), changed at once with every change of the choice, in an element with role="status". "Show" with too many loads nothing, says
      this sentence with role="alert", and the old table stays.
*/
import { Cases, once, plain } from "../browser.mjs";
import { explorer, grid, lake, loads, soon } from "../explorer.mjs";

const PROVES = ["portal/app/src/explorer/table/Choice.tsx", "portal/app/src/explorer/table/size.ts"];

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
const beside = (screen, words) => soon(async () => (await part(screen).getByRole("status").allInnerTexts()).map(plain).some((t) => t === words), true);

await cases.same("S-EXPL-038-3", '16 x 10 => "160 cells"', async () => {
  const screen = await visit("births");
  const before = await beside(screen, "170 cells");
  await (await group(screen, "Areas")).getByRole("checkbox", { name: "Poland" }).uncheck();
  const after = await beside(screen, "160 cells");
  await (await group(screen, "Sex")).getByRole("checkbox", { name: "women" }).check();
  return [before, after, await beside(screen, "320 cells"), (await loads(screen)).length];
}, [true, true, true, 1]);
await cases.end();
