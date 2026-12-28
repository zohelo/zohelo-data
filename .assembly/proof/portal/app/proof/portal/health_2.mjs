/*
Scenario check of PORT-030: the health page.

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
import { barriers, BROKEN, Cases, plain } from "../browser.mjs";
import { FILE, first, four, goods, part, state, titled, visit } from '../worlds/portal_health.mjs';

const PROVES = ["portal/app/src/health/page.tsx", "portal/app/src/health/state.ts", "portal/app/src/health/*", "portal/app/functions/api/health.js"];

const cases = new Cases();
await cases.same("S-PORT-030-1", '2 late, 1 failed, 1 waiting => title "3 of 148 sources need a look", part "Waits for you": 1', async () => {
  const screen = await first();
  return [await titled(screen, "3 of 148 sources need a look"), await part(screen, "Waits for you").getByRole("listitem").count()];
}, ["3 of 148 sources need a look", 1]);
await cases.same("S-PORT-030-1", "the one that waits says since when and what to do", async () => {
  const text = plain(await part(await first(), "Waits for you").getByRole("listitem").innerText());
  return ["knf", "22 Dec", "Download one file by hand."].filter((w) => !text.includes(w));
}, []);
for (const [name, words] of [
  ["ted_notices", ["Late", "15 Dec", "newest file refused", "Next run 28 Dec, 02:10"]],
  ["mrpips", ["Late", "22 Nov", "No new data for 50 days.", "Next run 28 Dec, 02:10"]],
  ["gus_bdl", ["Failed", "24 Dec", "page 503", "Needs a repair"]],
])
  await cases.same("S-PORT-030-1", `${name} says since when and what happens next`, async () => {
    const text = plain(await part(await first(), "Broken or late").getByRole("row").filter({ hasText: name }).innerText());
    return words.filter((w) => !text.includes(w));
  }, []);
await cases.same("S-PORT-030-1", "3 rows, the numbers of all states, and the days without a person", async () => {
  const screen = await first();
  const all = plain(await part(screen, "All sources").innerText());
  return [await part(screen, "Broken or late").getByRole("row").filter({ has: screen.page.getByRole("link") }).count(), ["Good 144", "Late 2", "Failed 1"].filter((w) => !all.includes(w)), plain(await part(screen, "Days without a person").innerText()).includes("7 in a row, goal 14")];
}, [3, [], true]);
await cases.same("S-PORT-030-1", "a source and a page below /health/ are one click away", async () => {
  const { page } = await first();
  return [await page.getByRole("link", { name: "gus_bdl", exact: true }).getAttribute("href"), await page.getByRole("link", { name: "Storage and cost" }).getAttribute("href")];
}, ["/source/gus_bdl", "/health/cost"]);

for (const [words, content] of [["cannot be read", BROKEN], ["is not there", undefined], ["is cut", '{"made": "2026-12']])
  await cases.same('S-DROP-0-0', `the file ${words} and no state was ever seen`, async () => {
    const screen = await visit({ [FILE]: content });
    return [await titled(screen, "Not known"), await goods(screen), screen.errors];
  }, ["Not known", 0, []]);

await cases.same("S-PORT-030-1", "everyone can use it: no barrier that a script finds, and it fits a phone of 360 pixels", async () => barriers(await visit(state(four)), 360), []);
await cases.end();
