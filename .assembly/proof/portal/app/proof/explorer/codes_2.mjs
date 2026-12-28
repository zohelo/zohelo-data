/*
Scenario check of EXPL-036: codes and totals in the table.

Written by the architect before the code. The parts:

  src/explorer/table/codes.ts     the sign of every code of a Value: missing "m", secret "c", not applicable "z", provisional "p", estimated "e"
  src/explorer/table/Table.tsx    A value that is null shows the sign alone, never 0 and never nothing; a value with a code shows both: "102.4 p".
      Below the table <ul aria-label="Codes"> with one line for every sign that is seen: "c: secret". No code: no list.
  src/explorer/table/totals.ts    the names of .assembly/agreed/portal/app/src/explorer/table/totals.ts
      total()   `members` is how many there should be; a value that is null or not there is missing. missingMembers(present, members) of src/kpis/missingMembers.ts decides whether there is a
                total and gives its note. The way is the first of rule.ways when none is given; a way that is not in rule.ways: { value: null, reason: rule.reason }. "sum" adds, "average"
                divides by those present, "last" takes the value of the newest period. A sum is rounded to the most decimals of its values.
  The total over the areas, from `ways` and `reason` of the line of the measure: a button "Total" with aria-pressed above the table. Pressed, the table gets a last row (or column, when areas stand in
  columns) "Total" with the total of the areas of the smallest level that is chosen, so Poland is not counted together with its voivodeships. The note stands behind the number: "1,234, 1 of 16 missing".
  No total for a cell: "no total: 25 percent missing". Without ways there is no button and the reason stands in its place. With several measures each column follows its own rule;
  the button is there when one of them has a way.
*/
import { barriers, Cases } from "../browser.mjs";
import { grid } from "../explorer.mjs";
import { at, codes, press, visit } from '../worlds/explorer_codes.mjs';

const PROVES = ["portal/app/src/explorer/table/codes.ts", "portal/app/src/explorer/table/Table.tsx", "portal/app/src/explorer/table/totals.ts"];

const cases = new Cases();

await cases.same("S-EXPL-036-1", 'secret => "c", "c: secret"', async () => {
  const screen = await visit("births", { [at("PL", 2025)]: [null, "secret"] });
  return [(await grid(screen)).rows[0].cells[9], (await codes(screen)).join()];
}, ["c", "c: secret"]);
await cases.same("S-EXPL-036-1", "the other codes, and a table without any", async () => {
  const screen = await visit("births", { [at("PL", 2025)]: [102.4, "provisional"], [at("PL", 2024)]: [7, "estimated"], [at("PL", 2023)]: [null, "missing"], [at("PL", 2022)]: [null, "not applicable"] });
  const plainOne = await visit();
  return [(await grid(screen)).rows[0].cells.slice(-4), (await codes(screen)).sort(), await plainOne.page.getByRole("list", { name: "Codes" }).count()];
}, [["z", "m", "7 e", "102.4 p"], ["e: estimated", "m: missing", "p: provisional", "z: not applicable"], 0]);

await cases.same("S-EXPL-036-1", "everyone can use it: no barrier that a script finds", async () => {
  const screen = await visit("births", { [at("PL", 2025)]: [null, "secret"] });
  await press(screen);
  return barriers(screen, 360);
}, []);
await cases.end();
