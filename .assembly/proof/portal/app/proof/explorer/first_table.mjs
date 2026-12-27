/*
Scenario check of EXPL-006: a sensible first table. Approved picture: screens/table.png.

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
import { barriers, Cases, once, plain } from "../browser.mjs";
import { EU, explorer, grid, lake, loads, number, soon, value, years } from "../explorer.mjs";

const PROVES = ["portal/app/src/explorer/table/page.tsx", "portal/app/src/explorer/table/first_choice.ts", "portal/app/src/explorer/table/Table.tsx"];

const cases = new Cases();
const first = once(() => explorer("table/page", { visit: "/explorer/m/births" }));
const visit = async (id, more = {}) => (await first()).again({ visit: `/explorer/m/${encodeURIComponent(id)}`, ...more });
const size = async (screen) => {
  const { rows } = await grid(screen);
  return `${rows.length} rows, ${rows[0].cells.length} columns`;
};
const names = async (screen) => (await grid(screen)).rows.map((r) => r.heads.at(-1));

await cases.same("S-EXPL-006-1", "23 years, 16 voivodeships => 17 rows, 10 columns", async () => {
  const screen = await visit("births");
  const wanted = "17 rows, 10 columns";
  const { head, rows } = await grid(screen);
  const right = rows.every((r, n) => n === 0 || r.heads.at(-1).localeCompare(rows[n - 1].heads.at(-1), "pl") > 0 || n === 1);
  return [await soon(() => size(screen), wanted), rows[0].heads.at(-1), right, head.at(-1).slice(-10), number(rows[0].cells[9]), (await loads(screen)).length];
}, ["17 rows, 10 columns", "Poland", true, years(2016, 2025), value("births", "PL", "2025", "sex=_T"), 1]);
await cases.same("S-EXPL-006-1", "numbers, an empty place, a code", async () => {
  const values = { "births|PL|2025|sex=_T": [1234567.25, ""], "births|PL|2024|sex=_T": [0, ""], "births|PL|2023|sex=_T": [null, "missing"] };
  const files = lake({ births: { limits: { "sex=_T": ["2017", "2025"] } } });
  const { cells } = (await grid(await visit("births", { special: { values }, files }))).rows[0];
  return [cells[9], cells[8], /\d/.test(cells[7]) || !cells[7], cells[0]];
}, ["1,234,567.25", "0", false, ""]);
await cases.same("S-EXPL-006-2", "countries => 27 rows", async () => {
  const screen = await visit("gdp");
  const [load] = await loads(screen);
  return [`${(await grid(screen)).rows.length} rows`, (await names(screen))[0], [...load.areas].sort()];
}, ["27 rows", "Poland", EU]);
await cases.same("S-EXPL-006-3", "sex, age => total of both", async () => {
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
await cases.same("S-EXPL-006-4", "3 => 3 columns", async () => `${(await grid(await visit("short"))).rows[0].cells.length} columns`, "3 columns");
await cases.same("S-EXPL-006-1", "an unknown measure, and values that cannot be read", async () => {
  const screen = await visit("births", { special: { failed: ["births"] } });
  return [await (await visit("nothing")).says("There is no measure nothing."), await screen.says("The values could not be loaded."), await screen.page.getByRole("heading", { level: 1, name: "Births" }).count(), await screen.page.getByRole("button", { name: "Try again" }).count()];
}, [true, true, 1, 1]);
await cases.same("S-EXPL-006-1", "everyone can use it: no barrier that a script finds", async () => {
  const screen = await visit("births");
  await grid(screen);
  return barriers(screen, 360);
}, []);
await cases.same("S-EXPL-006-1", "the same while the values load", async () => barriers(await visit("births", { special: { held: true } })), []);
await cases.end();
