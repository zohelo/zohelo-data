/*
Scenario check of EXPL-035: up to 10 measures in one table.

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
import { Cases, plain } from "../browser.mjs";
import { soon } from "../explorer.mjs";
import { add, dialog, part, visit } from '../worlds/explorer_several.mjs';

const PROVES = ["portal/app/src/explorer/table/measures.ts", "portal/app/src/explorer/table/AddMeasure.tsx", "portal/app/src/explorer/table/page.tsx"];

const cases = new Cases();

await cases.same("S-EXPL-035-2", 'A and M => "These two do not share a period."', async () => {
  const screen = await visit();
  await add(screen, "Wages by month");
  const said = plain(await dialog(screen).getByRole("alert").innerText()).includes("These two do not share a period.");
  const fits = (await dialog(screen).getByRole("list", { name: "These fit" }).getByRole("button").allInnerTexts()).map(plain);
  await dialog(screen).getByRole("list", { name: "These fit" }).getByRole("button").first().click();
  return [said, fits[0], fits.length <= 5 && !fits.some((name) => /month|Population/.test(name)), await dialog(screen).count(), await part(screen).getByRole("button", { name: "Remove Registered unemployment rate" }).count()];
}, [true, "Registered unemployment rate", true, 0, 1]);
await cases.same("S-EXPL-035-2", "no common area", async () => {
  const screen = await visit();
  await add(screen, "People in communes");
  return plain(await dialog(screen).getByRole("alert").innerText()).includes("These two do not share an area.");
}, true);

await cases.same("S-EXPL-035-3", '11th => "At most 10 measures"', async () => {
  const screen = await visit();
  for (let n = 0; n < 9; n++) await add(screen, `Extra ${n}.`);
  await soon(() => part(screen).getByRole("button", { name: /^Remove / }).count(), 9);
  const off = await part(screen).getByRole("button", { name: "Add a measure" }).isDisabled();
  return [off, await screen.says("At most 10 measures"), await part(screen).getByRole("button", { name: /^Remove / }).count()];
}, [true, true, 9]);
await cases.end();
