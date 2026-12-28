/*
Scenario check of PORT-035: twelve weeks at a glance, on the health page.

Written by the architect before the code. The parts:

  functions/api/runs.js   onRequestGet({ request, env }), files from env.LAKEHOUSE, 503 when one cannot be read:
                            /api/runs                        the content of _control/runs.json: { made, runs: [{ run, source, start,
                                                             end, result, reason }] }, one line per run and source
                            /api/runs?run=77&date=2026-12-15 the records of one run: every file _control/runs/2026-12-15/77-*.json
                                                             (.assembly/agreed/ops/runs/record.py). The date is the day of its
                                                             start in UTC. A run or date of another form: 400, nothing is read.
  src/runs/Grid.tsx       no props. <section aria-label="Runs of the last 12 weeks"> with a grid (role="grid"), one row per source,
                          12 columns, the last is the week of today. A week begins on Monday, by the clock of the browser.
      cell                role="gridcell" with aria-label   nbp, week of 14 Dec: Failed   and the shape of StateMark, or
                          nbp, week of 14 Dec: no run planned   and nothing in it. A week with several runs shows the worst.
      result to state     good: good.  failed, stopped by the system: failed.  not started: late.  stopped by a person: on hold.
      rows                sources with a week that is not good first, then by name. The first 6, and a button
                          "Show all 148 sources" when there are more.
      keys                one cell can be reached by Tab, at first the first one. The arrows move, and stop at the border. Enter or
                          a click opens the run. The focus is visible.
      not readable        <Message what="The runs could not be read." ...>; the rest of the health page stays.
  src/runs/RunView.tsx    a window (role="dialog") with the name   nbp, 15 Dec   , closed by Escape, which leads back to the cell.
                          One line per step, in the order of their start:
                            Loading stopped after 4 minutes: new column comment.     a step that is not good, with its reason
                            Fetching took 12 minutes.                                a good one; "less than a minute", "1 minute"
                          Words for the step: landing.* Fetching, bronze.* Loading, gold.publish Publishing, silver_gold.* and
                          other gold.* Building, any other its own name. The start of each step stands there: 02:10.
                          A link "Log" leads to https://github.com/zohelo/zohelo-data/actions/runs/77
  src/health/page.tsx     shows Grid as its last part.
*/
import { barriers, Cases, plain } from "../browser.mjs";
import { first, focus, keyboard, part, row } from '../worlds/portal_runs.mjs';

const PROVES = ["portal/app/src/runs/Grid.tsx", "portal/app/src/runs/*", "portal/app/functions/api/runs.js", "portal/app/src/health/page.tsx"];

const cases = new Cases();

await cases.same("S-PORT-035-1", "6 of 7 sources, those with a fault first; the button shows all", async () => {
  const screen = await (await first()).again();
  const names = async () => (await part(screen).getByRole("rowheader").allInnerTexts()).map(plain);
  await row(screen, "nbp").waitFor();
  const before = await names();
  await part(screen).getByRole("button", { name: "Show all 7 sources" }).click();
  return [before, await names()];
}, [["nbp", "who", "calm_a", "calm_b", "calm_c", "calm_d"], ["nbp", "who", "calm_a", "calm_b", "calm_c", "calm_d", "oecd"]]);
await cases.same("S-PORT-035-4", "Tab reaches the first cell, and only one cell of the grid is a stop", async () => [await focus(await keyboard()), await part(await keyboard()).locator('[role="gridcell"][tabindex="0"]').count()], [["nbp, week of 5 Oct: Good", true], 1]);
await cases.same("S-PORT-035-4", "Escape leads back; down, left three times, up twice stops at the border", async () => {
  const screen = await keyboard();
  await screen.page.keyboard.press("Escape");
  const back = await focus(screen);
  const way = [];
  for (const key of ["ArrowDown", "ArrowLeft", "ArrowLeft", "ArrowLeft", "ArrowUp", "ArrowUp"]) {
    await screen.page.keyboard.press(key);
    way.push((await focus(screen))[0].replace("week of ", ""));
  }
  return [back[0], await screen.page.getByRole("dialog").count(), way];
}, ["nbp, week of 19 Oct: Good", 0, ["who, 19 Oct: Good", "who, 12 Oct: Good", "who, 5 Oct: Good", "who, 5 Oct: Good", "nbp, 5 Oct: Good", "nbp, 5 Oct: Good"]]);

await cases.same("S-PORT-035-1", "everyone can use the grid, and the page fits a phone of 360 pixels", async () => barriers(await (await first()).again(), 360), []);
await cases.end();
