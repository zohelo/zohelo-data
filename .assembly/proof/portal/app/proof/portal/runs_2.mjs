/*
Scenario check of PORT-034: twelve weeks at a glance, on the health page.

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
import { Cases } from "../browser.mjs";
import { count, files, first, marks, part, row, run } from '../worlds/portal_runs.mjs';

const PROVES = ["portal/app/src/health/page.tsx", "portal/app/src/runs/Grid.tsx", "portal/app/src/runs/*", "portal/app/functions/api/runs.js"];

const cases = new Cases();

await cases.same("S-PORT-034-1", "week 51 failed => 11 good, 1 failed, 12 marks", async () => {
  const screen = await first();
  const all = await marks(screen, "nbp");
  const drawn = await row(screen, "nbp").getByRole("gridcell").evaluateAll((cells) => cells.filter((c) => c.querySelector("svg, [data-state]")).length);
  return `${count(all, "Good")} good, ${count(all, "Failed")} failed, ${drawn} marks`;
}, "11 good, 1 failed, 12 marks");
await cases.same("S-PORT-034-1", "the failed one stands in the week of 14 December, the last week is that of today", async () => (await marks(await first(), "nbp")).slice(-3), ["7 Dec: Good", "14 Dec: Failed", "21 Dec: Good"]);
await cases.same("S-PORT-034-1", "the first week", async () => (await marks(await first(), "nbp"))[0], "5 Oct: Good");
await cases.same("S-PORT-034-1", "a run that did not start, one stopped by a person, one stopped by the system", async () => (await marks(await first(), "who")).slice(-5, -2), ["23 Nov: Failed", "30 Nov: On hold", "7 Dec: Late"]);
await cases.same("S-PORT-034-1", "two runs in a week show the worse one, and a week begins on Monday in Warsaw", async () => {
  const more = [run("nbp", 0), run("nbp", 0, "failed", { run: "7" }), run("nbp", 1, "good", { start: "2026-12-13T22:50:00Z" }), run("nbp", 1, "failed", { run: "8", start: "2026-12-13T23:10:00Z" })];
  return (await marks(await (await first()).again({ files: { ...files, "_control/runs.json": { runs: more } } }), "nbp")).slice(-3);
}, ["7 Dec: Good", "14 Dec: Failed", "21 Dec: Failed"]);

await cases.same("S-PORT-034-3", "monthly source, 3 runs in 12 weeks => 9 empty, 3 marks", async () => {
  const screen = await (await first()).again();
  await part(screen).getByRole("button", { name: "Show all 7 sources" }).click();
  const all = await marks(screen, "oecd");
  const empty = await row(screen, "oecd").getByRole("gridcell").evaluateAll((cells) => cells.filter((c) => c.getAttribute("aria-label").endsWith(": no run planned") && !c.querySelector("svg, [data-state]")).length);
  return `${empty} empty, ${count(all, "Good")} marks`;
}, "9 empty, 3 marks");

await cases.end();
