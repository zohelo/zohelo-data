/*
Scenario check of EXPL-010: codes and totals in the table.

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
import { Cases, mount } from "../browser.mjs";
import { value } from "../explorer.mjs";

const PROVES = ["portal/app/src/explorer/table/totals.ts", "portal/app/src/explorer/table/codes.ts", "portal/app/src/explorer/table/Table.tsx"];

const cases = new Cases();

await cases.same("S-EXPL-010-2", "the ways of totals.ts", async () => {
  const screen = await mount({ entry: 'import { total } from "@/explorer/table/totals"; Object.assign(window, { total });' });
  return screen.page.evaluate(() => {
    const values = [["2023", 1.1], ["2024", 2.2], ["2025", 4]].map(([period, value]) => ({ area: "PL", period, breakdowns: {}, value, code: "" }));
    const rule = { ways: ["last", "average", "sum"], reason: "" };
    return [window.total(values, 3, rule), window.total(values, 3, rule, "sum"), window.total(values, 3, rule, "average").value.toFixed(3), window.total(values, 3, { ways: [], reason: "A rate cannot be added up." }), window.total(values, 3, { ways: ["last"], reason: "No." }, "sum")];
  });
}, [{ value: 4, note: "" }, { value: 7.3, note: "" }, "2.433", { value: null, reason: "A rate cannot be added up." }, { value: null, reason: "No." }]);
await cases.end();
