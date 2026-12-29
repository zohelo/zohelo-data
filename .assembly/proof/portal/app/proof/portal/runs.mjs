/*
Scenario check of PORT-004: twelve weeks at a glance, on the health page.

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

A function is a file like portal/app/functions/api/measures.js: export async function onRequestGet({ request, env }).
env.LAKEHOUSE.get("<path>") gives null when there is no such file, else an object with json(), text() and body; it throws
when the storage does not answer. The answer is JSON with "cache-control": "no-store". functions/_middleware.js has
checked the sign-in before, so a function does nothing for it.
*/
import { ask, Cases } from "../browser.mjs";
import { files } from '../worlds/portal_runs.mjs';

const PROVES = ["portal/app/functions/api/runs.js", "portal/app/src/runs/RunView.tsx", "portal/app/src/runs/*", "portal/app/src/health/page.tsx"];

const cases = new Cases();

await cases.same("S-PORT-004-2", "the server reads nothing for a run or a date of another form", async () => {
  const asked = [];
  const status = [];
  for (const query of ["run=../x&date=2026-12-15", "run=77&date=..%2Fstate", "run=77"]) status.push((await ask(`/api/runs?${query}`, { files }, {}, asked)).status);
  return [status, asked];
}, [[400, 400, 400], []]);

await cases.end();
