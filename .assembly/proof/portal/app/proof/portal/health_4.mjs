/*
Scenario check of PORT-032: the health page.

Written by the architect before the code. The parts:

  functions/api/health.js   export async function onRequestGet({ env }): the content of _control/health.json from env.LAKEHOUSE
                            (names: .assembly/agreed/ops/runs/health.py). When it is missing or cannot be read: status 503.
  src/health/state.ts       what the page makes of it. A source has several entries, one per step; its state is the first of
                            ended, on hold, waiting, failed, late, good that one of them has. A file made more than 2 hours ago is not known.
  src/health/page.tsx       page = { address: "/", name: "Health", menu: 1 }. Times are those of the browser: 11:47, days: 24 Dec.
      title (h1)            3 of 148 sources need a look              late and failed ones are counted, waiting ones not
                            Everything is all right. Nothing waits for you.
                            Everything is all right. 1 thing waits for you.        (2 things wait for you.)
                            Not known since 11:47                     too old, or not readable: the time of the last state
                            Not known since 26 Dec, 11:47             the same on another day
                            Not known                                 not readable and this browser never saw one
      parts                 <section aria-label="...">:
        Waits for you       a list, one <li> per source with the state "waiting": name, since when, reason. Without one:
                            Nothing waits for you.
        Broken or late      a table, one row per source: StateMark, name, since when, reason, what happens next:
                            Next run 28 Dec, 02:10   or, without next_run,   Needs a repair
                            Left out when there is none.
        All sources         StateMark and number for each state that occurs
        Days without a person   "7 in a row, goal 14" from "quiet"; left out when the file has none
      links                 the name of a source leads to /source/<name>. Every page of shell/pages.ts whose address begins with
                            /health/ is linked with its name.
      The page asks again every 5 minutes and looks at the age every minute. It keeps the time of the last state in the
      browser (localStorage). When the state is not known, no source is shown as good: the parts say Not known.
*/
import { BROKEN, Cases, plain } from "../browser.mjs";
import { FILE, calm, first, good, goods, old, part, state, titled, visit } from '../worlds/portal_health.mjs';

const PROVES = ["portal/app/src/health/page.tsx", "portal/app/src/health/state.ts", "portal/app/src/health/*", "portal/app/functions/api/health.js"];

const cases = new Cases();
for (const [name, words] of [
  ["ted_notices", ["Late", "15 Dec", "newest file refused", "Next run 28 Dec, 02:10"]],
  ["mrpips", ["Late", "22 Nov", "No new data for 50 days.", "Next run 28 Dec, 02:10"]],
  ["gus_bdl", ["Failed", "24 Dec", "page 503", "Needs a repair"]],
])
  await cases.same('S-DROP-0-0', `${name} says since when and what happens next`, async () => {
    const text = plain(await part(await first(), "Broken or late").getByRole("row").filter({ hasText: name }).innerText());
    return words.filter((w) => !text.includes(w));
  }, []);
await cases.same("S-PORT-032-4", 'made 11:47, now 14:47 => "Not known since 11:47", 0 green marks', async () => {
  const screen = await visit(old);
  const found = await titled(screen, "Not known since 11:47");
  return `"${found}", ${await goods(screen)} green marks`;
}, '"Not known since 11:47", 0 green marks');
await cases.same("S-PORT-032-4", "made the day before", async () => titled(await visit(state(good(3), "2026-12-26T10:47:00Z")), "Not known since 26 Dec, 11:47"), "Not known since 26 Dec, 11:47");
await cases.same("S-PORT-032-4", "a page that stays open gets old too", async () => {
  const screen = await visit(old, { now: "2026-12-27T13:30:00+01:00" });
  const before = await titled(screen, calm);
  await screen.clock.runFor(20 * 60_000);
  return [before, await titled(screen, "Not known since 11:47"), await goods(screen)];
}, [calm, "Not known since 11:47", 0]);

await cases.same("S-PORT-032-5", '503 => "Not known", last state 11:47', async () => {
  const files = { ...old };
  const screen = await visit(files, { now: "2026-12-27T12:30:00+01:00" });
  await titled(screen, calm);
  files[FILE] = BROKEN;
  await screen.page.reload();
  return [await titled(screen, "Not known since 11:47"), await goods(screen)];
}, ["Not known since 11:47", 0]);
for (const [words, content] of [["cannot be read", BROKEN], ["is not there", undefined], ["is cut", '{"made": "2026-12']])
  await cases.same('S-DROP-0-0', `the file ${words} and no state was ever seen`, async () => {
    const screen = await visit({ [FILE]: content });
    return [await titled(screen, "Not known"), await goods(screen), screen.errors];
  }, ["Not known", 0, []]);

await cases.end();
