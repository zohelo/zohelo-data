/*
Scenario check of EXPL-007: choose areas, periods and breakdowns.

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
import { barriers, Cases } from "../browser.mjs";
import { grid, loads, number, soon, value } from "../explorer.mjs";
import { button, group, show, tick, visit } from '../worlds/explorer_choice.mjs';

const PROVES = ["portal/app/src/explorer/table/Choice.tsx", "portal/app/src/explorer/table/page.tsx", "portal/app/src/explorer/table/choice.ts"];

const cases = new Cases();

await cases.same("S-EXPL-007-1", "3 changes, Show => 1 load", async () => {
  const screen = await visit();
  await tick(screen, "Areas", "Poland", "łódzkie");
  await tick(screen, "Periods", "2020", "2021", "2022");
  await tick(screen, "Sex", "women", /^men/);
  await screen.page.waitForTimeout(300);
  const before = (await loads(screen)).length;
  await show(screen);
  const after = await soon(async () => (await loads(screen)).length, 2);
  const [last] = (await loads(screen)).slice(-1);
  await screen.page.waitForTimeout(300);
  return [`${after - before} load`, before, (await loads(screen)).length, [...last.areas].sort(), last.periods, [...last.breakdowns.sex].sort()];
}, ["1 load", 1, 2, ["PL", "TERC:10"], ["2020", "2021", "2022"], ["F", "M"]]);
await cases.same("S-EXPL-007-1", "the table is the one that was chosen", async () => {
  const screen = await visit();
  await tick(screen, "Areas", "łódzkie");
  await tick(screen, "Periods", "2004", "2025");
  await tick(screen, "Sex", "women");
  await show(screen);
  const wanted = ["2004", "2025"].map((year) => value("births", "TERC:10", year, "sex=F"));
  return [await soon(async () => (await grid(screen)).rows.flatMap((r) => r.cells.map(number)), wanted), await button(screen, "Areas: 1 chosen").count(), await button(screen, "Sex: women").count()];
}, [["2004", "2025"].map((year) => value("births", "TERC:10", year, "sex=F")), 1, 1]);

await cases.same("S-EXPL-007-1", "everyone can use it: no barrier that a script finds", async () => {
  const screen = await visit();
  await group(screen, "Areas");
  return barriers(screen, 360);
}, []);
await cases.end();
