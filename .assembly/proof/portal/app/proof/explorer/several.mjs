/*
Scenario check of EXPL-009: up to 10 measures in one table.

Written by the architect before the code. The parts:

  src/explorer/table/measures.ts      which measures fit: the same `frequency`, years that overlap, and at least one common level in `areas`. Without React.
      A chosen measure is read by its own call of readValues() with the same areas and periods; breakdowns of its own are totals.
  src/explorer/table/AddMeasure.tsx   the button "Add a measure" in the part "What to show" opens <div role="dialog" aria-label="Add a measure"> with a searchbox "Find a measure" and a list of buttons
      with the names, at most 20, found as on the page /explorer. Those that do not fit are in the list too. A button adds the measure, the dialog closes; the table changes with "Show".
      Another frequency or no common years: "These two do not share a period."  No common area level: "These two do not share an area."  Then the dialog stays, says it with
      role="alert" and shows under "These fit" (role="list" with this name) up to 5 measures that fit, first those of the same subject.
      In the part "What to show" every measure is named; from the second on it has a button "Remove <name>".
      With 10 measures "Add a measure" is disabled and "At most 10 measures" stands beside it.
  With more than one measure the part "Measure" stands in the columns, outside the period. The heading of a measure has its name and below it unit and publisher: "PLN, GUS". A
  measure that cannot be read has the heading and "could not be read"; the others are shown.
*/
import { barriers, Cases } from "../browser.mjs";
import { grid, loads, number, soon, value } from "../explorer.mjs";
import { add, dialog, heads, part, show, visit } from '../worlds/explorer_several.mjs';

const PROVES = ["portal/app/src/explorer/table/AddMeasure.tsx", "portal/app/src/explorer/table/page.tsx", "portal/app/src/explorer/table/measures.ts"];

const cases = new Cases();

await cases.same("S-EXPL-009-1", '2 measures => "PLN, GUS" and "percent, GUS"', async () => {
  const screen = await visit();
  await add(screen, "Registered unemployment rate");
  await screen.page.waitForTimeout(200);
  const before = (await loads(screen)).length;
  await show(screen);
  const units = async () => {
    const all = await heads(screen);
    return ["PLN, GUS", "percent, GUS"].filter((unit) => all.some((head) => head.endsWith(unit)));
  };
  const said = await soon(units, ["PLN, GUS", "percent, GUS"]);
  const [poland] = (await grid(screen)).rows;
  const wanted = ["wages", "registered_unemployment_rate"].map((id) => value(id, "PL", "2025"));
  return [said, before, poland.cells.length, [number(poland.cells[9]), number(poland.cells[19])].join() === wanted.join()];
}, [["PLN, GUS", "percent, GUS"], 1, 20, true]);
await cases.same("S-EXPL-009-1", "one that cannot be read, and one that is taken away again", async () => {
  const screen = await visit({ special: { failed: ["births"] } });
  await add(screen, "Births");
  await show(screen);
  const said = await screen.says("could not be read");
  const kept = number((await grid(screen)).rows[0].cells[9]) === value("wages", "PL", "2025");
  await part(screen).getByRole("button", { name: "Remove Births" }).click();
  await show(screen);
  return [said, kept, await soon(async () => (await grid(screen)).rows[0].cells.length, 10)];
}, [true, true, 10]);

await cases.same("S-EXPL-009-1", "everyone can use it: no barrier that a script finds", async () => {
  const screen = await visit();
  await part(screen).getByRole("button", { name: "Add a measure" }).click();
  await dialog(screen).waitFor();
  return barriers(screen);
}, []);
await cases.end();
