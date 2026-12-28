/*
Scenario check of EXPL-037: codes and totals in the table.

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
import { Cases } from "../browser.mjs";
import { grid, number, soon } from "../explorer.mjs";
import { at, press, sum, total, visit } from '../worlds/explorer_codes.mjs';

const PROVES = ["portal/app/src/explorer/table/Table.tsx", "portal/app/src/explorer/table/codes.ts", "portal/app/src/explorer/table/totals.ts"];

const cases = new Cases();

await cases.same("S-EXPL-037-2", "births => sum of 16", async () => {
  const screen = await visit();
  await press(screen);
  await soon(async () => number(await total(screen)), sum());
  const text = await total(screen);
  return [number(text) === sum() ? "sum of 16" : `${text}, not ${sum()}`, text.includes("missing"), (await grid(screen)).rows.length];
}, ["sum of 16", false, 18]);
await cases.same("S-EXPL-037-3", 'rate => "A rate cannot be added up."', async () => {
  const screen = await visit("registered_unemployment_rate");
  return [await screen.page.getByRole("button", { name: "Total", exact: true }).count(), await screen.says("A rate cannot be added up.")];
}, [0, true]);
await cases.same("S-EXPL-037-4", '15 of 16 => total, "1 of 16 missing"', async () => {
  const screen = await visit("births", { [at("TERC:12", 2025)]: [null, "secret"] });
  await press(screen);
  await soon(async () => (await total(screen)).includes("missing"), true);
  const [amount, ...note] = (await total(screen)).split(", ");
  return [number(amount) === sum(["TERC:12"]), note.join(", ")];
}, [true, "1 of 16 missing"]);
await cases.same("S-EXPL-037-4", "too many are missing", async () => {
  const values = Object.fromEntries(["02", "04", "06", "08"].map((code) => [at(`TERC:${code}`, 2025), [null, "missing"]]));
  const screen = await visit("births", values);
  await press(screen);
  return soon(() => total(screen), "no total: 25 percent missing");
}, "no total: 25 percent missing");
await cases.end();
