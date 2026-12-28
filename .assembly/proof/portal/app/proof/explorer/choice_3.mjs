/*
Scenario check of EXPL-032: choose areas, periods and breakdowns.

Written by the architect before the code. The parts:

  src/explorer/table/choice.ts     what is chosen and what has values: without React, so that it can be read by the address and the size of the table
  src/explorer/table/Choice.tsx    the part "What to show" of the page: a line of buttons with aria-expanded and the button "Show"
      buttons     "Areas: 17 chosen", "Periods: 10 chosen", "<breakdown>: total" for the total alone, else "<breakdown>: 2 chosen", "<breakdown>: men" for one member
      a button opens <div role="group" aria-label="Areas">, "Periods" or the name of the breakdown, below the line; one at a time. In each group there are checkboxes with
                  the names, and the buttons "Choose all" and "Choose none" for those that are listed now (the others stay as they are)
      Areas       also a searchbox "Find an area" and two select fields: "Area level" (Any, country, voivodeship, county, commune; only what is there) and
                  "Voivodeship" (Any, then their names; not there without voivodeships in the block): itself and all below it (Area.parent). The search looks for the
                  beginning of the name or of a word in it, small letters, without the Polish signs. At most 200 are drawn, and "and 2,277 more" below them;
                  "Choose all" takes them all.
      Periods     the newest first. A period in which none of the chosen members has a value (Block.limits) has "no values" behind its name.
  Nothing is loaded before "Show" is pressed. Then readValues() is called once and the table changes. A total that is chosen need not be named in the Choice.
  A choice that has no value anywhere: "This choice has no values. There are values from 2015." (the first period in which the chosen members have one; "until 2012" when
  they end before), nothing is loaded and the old table stays. Nothing chosen in a part: "Choose at least one area." (period, the name of the breakdown).
*/
import { Cases, plain } from "../browser.mjs";
import { area, lake, POLAND, soon, VOIVODESHIPS } from "../explorer.mjs";
import { button, group, visit } from '../worlds/explorer_choice.mjs';

const PROVES = ["portal/app/src/explorer/table/choice.ts", "portal/app/src/explorer/table/Choice.tsx", "portal/app/src/explorer/table/page.tsx"];

const cases = new Cases();

await cases.same("S-EXPL-032-4", '"kra" => Kraków, krakowski, krasnostawski ...', async () => {
  const some = [["1261", "Kraków", "12"], ["1206", "krakowski", "12"], ["0606", "krasnostawski", "06"], ["0607", "kraśnicki", "06"], ["1201", "bocheński", "12"], ["1001", "bełchatowski", "10"]];
  const filled = Array.from({ length: 374 }, (_, n) => [`14${n}`, `powiat ${n}`, "14"]);
  const counties = [...some, ...filled].map(([key, name, parent]) => area(`TERC:${key}`, "county", name, name, `TERC:${parent}`));
  const screen = await visit({ files: lake({ births: { areas: [POLAND, ...VOIVODESHIPS, ...counties] } }) });
  const place = await group(screen, "Areas");
  const listed = async () => (await place.getByRole("checkbox").evaluateAll((all) => all.map((box) => (box.labels?.[0]?.innerText ?? box.getAttribute("aria-label") ?? "").trim()))).sort();
  await place.getByLabel("Area level", { exact: true }).selectOption({ label: "county" });
  const all = (await listed()).length;
  await place.getByRole("searchbox", { name: "Find an area" }).fill("kra");
  const found = await soon(listed, ["Kraków", "krakowski", "krasnostawski", "kraśnicki"].sort());
  await place.getByRole("searchbox", { name: "Find an area" }).fill("");
  await place.getByLabel("Voivodeship", { exact: true }).selectOption({ label: "małopolskie" });
  const within = await soon(listed, ["Kraków", "bocheński", "krakowski"].sort());
  await place.getByLabel("Voivodeship", { exact: true }).selectOption({ label: "mazowieckie" });
  await place.getByRole("button", { name: "Choose all" }).click();
  return [all, found, within, plain(await button(screen, /^Areas: /).innerText())];
}, [200, ["Kraków", "krakowski", "krasnostawski", "kraśnicki"].sort(), ["Kraków", "bocheński", "krakowski"].sort(), "Areas: 391 chosen"]);
await cases.end();
