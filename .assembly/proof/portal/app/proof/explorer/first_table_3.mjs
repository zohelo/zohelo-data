/*
Scenario check of EXPL-030: a sensible first table. Approved picture: screens/table.png.

Written by the architect before the code. The parts:

  src/explorer/table/first_choice.ts   export function firstChoice(block: Block): Choice
      periods      the newest 10, or all when there are fewer; the newest last
      areas        Poland and its voivodeships when there are voivodeships; else the countries of the EU that are there (a list of the 27 keys, those of
                   gold.dim_geography, EL for Greece); else Poland; else the first 50 areas. Poland first, then by name in Polish order (localeCompare "pl").
                   Groups of countries (level "aggregate") are left out.
      breakdowns   left out: totals
  src/explorer/table/page.tsx          page = { address: "/explorer/m/:id", name: "Table of a measure" }, not in the menu, inside <Frame>. It asks loadMeasures(), loadBlock()
                   and readValues() (explorer/values/read.ts), the last one once.
      way back     a link "Explorer" to /explorer and the subject;  h1: the name of the measure;  below it unit and publisher
      part         <section aria-label="What to show">: for every breakdown a button "<name>: total" with aria-expanded that opens <div role="group" aria-label="<name>">
                   with the names of its members. EXPL-007 makes a choice of it.
      Not known    "There is no measure <id>."   Not readable: <Message what="The values could not be loaded." onRetry>, the page stays
                   While it loads <Waiting what="Loading the values" />.
  src/explorer/table/Table.tsx         one <table> with a <caption> (name of the measure, visually hidden is enough). Areas in rows, <th scope="row">; periods in columns,
                   <th scope="col">, the oldest first. The name of the area is the English one. Numbers as "1,234.5": groups of three with a comma, a decimal point,
                   as many decimals as the value has, at most 4; to the right. A combination that has no value: an empty cell. A value that is null: its code word.
                   Up to 5,000 cells are all in the page; a larger table may draw only the part that is seen and says its size with aria-rowcount and
                   aria-colcount. The table scrolls by itself, in an element with tabindex="0", role="region" and a name; the first column and the heads stay.
*/
import { Cases, plain } from "../browser.mjs";
import { grid, number, value } from "../explorer.mjs";
import { visit } from '../worlds/explorer_first_table.mjs';

const PROVES = ["portal/app/src/explorer/table/page.tsx", "portal/app/src/explorer/table/first_choice.ts", "portal/app/src/explorer/table/Table.tsx"];

const cases = new Cases();

await cases.same("S-EXPL-030-3", "sex, age => total of both", async () => {
  const screen = await visit("ages");
  const [poland] = (await grid(screen)).rows;
  const total = number(poland.cells[9]) === value("ages", "PL", "2025", "sex=_T,age=TOTAL");
  const part = screen.page.getByRole("region", { name: "What to show" });
  const opened = [];
  for (const [name, words] of [["Sex", ["women", "men"]], ["Age", ["0 to 14 years"]]]) {
    await part.getByRole("button", { name: new RegExp(`^${name}: total`) }).click();
    const text = plain(await part.getByRole("group", { name, exact: true }).innerText());
    opened.push(words.every((w) => text.includes(w)));
  }
  return total && opened.every(Boolean) ? "total of both" : `${total}, ${opened}`;
}, "total of both");
await cases.same("S-EXPL-030-4", "3 => 3 columns", async () => `${(await grid(await visit("short"))).rows[0].cells.length} columns`, "3 columns");
await cases.end();
