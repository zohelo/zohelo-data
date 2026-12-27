/*
Scenario check of PORT-003: the health page.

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
import { barriers, BROKEN, Cases, cutOff, mount, once, plain, silence } from "../browser.mjs";

const PROVES = ["portal/app/src/health/*", "portal/app/functions/api/health.js"];

const FILE = "_control/health.json";
const entry = (source, state = "good", more = {}) => ({ source, step: "", state, since: "2026-12-20T01:10:00Z", last_good: "2026-12-20T01:10:00Z", next_run: "2026-12-28T01:10:00Z", reason: "", ...more });
const good = (count) => Array.from({ length: count }, (_, i) => entry(`source_${i + 1}`));
const state = (sources, made = "2026-12-27T13:20:00Z") => ({ [FILE]: { made, newest_record: made, sources, quiet: { days: 7, goal: 14, last_break: "2026-12-20" } } });
const four = [
  ...good(144),
  entry("knf", "waiting", { since: "2026-12-22T09:00:00Z", reason: "Download one file by hand.", next_run: "" }),
  entry("ted_notices", "late", { since: "2026-12-15T09:00:00Z", reason: "newest file refused" }),
  entry("mrpips", "late", { since: "2026-11-22T09:00:00Z", reason: "No new data for 50 days." }),
  entry("gus_bdl", "failed", { since: "2026-12-24T01:10:00Z", reason: "page 503", next_run: "" }),
];
const cost = `export const page = { address: "/health/cost", name: "Storage and cost" }; export default () => <h1>Cost</h1>;`;
const open = (files, more = {}) => mount({ page: "src/health/page.tsx", now: "2026-12-27T14:47:00+01:00", files, extra: { "health/cost/page.tsx": cost }, ...more });
const first = once(() => open(state(four)));
const visit = async (files, more) => (await first()).again({ files, ...more });
const title = async (screen) => {
  await screen.page.locator("h1").first().waitFor();
  return plain(await screen.page.locator("h1").first().innerText());
};
/** Waits for the title, so that what is loaded has arrived; a wrong one is answered as it is. */
const titled = async (screen, words) => {
  await screen.page.getByRole("heading", { level: 1, name: words, exact: true }).waitFor().catch(() => undefined);
  return title(screen);
};
const part = (screen, name) => screen.page.getByRole("region", { name, exact: true });
const goods = async ({ page }) => page.getByText("Good", { exact: true }).count();

const cases = new Cases();
await cases.same("S-PORT-003-1", '2 late, 1 failed, 1 waiting => title "3 of 148 sources need a look", part "Waits for you": 1', async () => {
  const screen = await first();
  return [await titled(screen, "3 of 148 sources need a look"), await part(screen, "Waits for you").getByRole("listitem").count()];
}, ["3 of 148 sources need a look", 1]);
await cases.same("S-PORT-003-1", "the one that waits says since when and what to do", async () => {
  const text = plain(await part(await first(), "Waits for you").getByRole("listitem").innerText());
  return ["knf", "22 Dec", "Download one file by hand."].filter((w) => !text.includes(w));
}, []);
for (const [name, words] of [
  ["ted_notices", ["Late", "15 Dec", "newest file refused", "Next run 28 Dec, 02:10"]],
  ["mrpips", ["Late", "22 Nov", "No new data for 50 days.", "Next run 28 Dec, 02:10"]],
  ["gus_bdl", ["Failed", "24 Dec", "page 503", "Needs a repair"]],
])
  await cases.same("S-PORT-003-1", `${name} says since when and what happens next`, async () => {
    const text = plain(await part(await first(), "Broken or late").getByRole("row").filter({ hasText: name }).innerText());
    return words.filter((w) => !text.includes(w));
  }, []);
await cases.same("S-PORT-003-1", "3 rows, the numbers of all states, and the days without a person", async () => {
  const screen = await first();
  const all = plain(await part(screen, "All sources").innerText());
  return [await part(screen, "Broken or late").getByRole("row").filter({ has: screen.page.getByRole("link") }).count(), ["Good 144", "Late 2", "Failed 1"].filter((w) => !all.includes(w)), plain(await part(screen, "Days without a person").innerText()).includes("7 in a row, goal 14")];
}, [3, [], true]);
await cases.same("S-PORT-003-1", "a source and a page below /health/ are one click away", async () => {
  const { page } = await first();
  return [await page.getByRole("link", { name: "gus_bdl", exact: true }).getAttribute("href"), await page.getByRole("link", { name: "Storage and cost" }).getAttribute("href")];
}, ["/source/gus_bdl", "/health/cost"]);

const calm = "Everything is all right. Nothing waits for you.";
await cases.same("S-PORT-003-2", `148 good => "Everything is all right. Nothing waits for you."`, async () => {
  const screen = await visit(state(good(148)));
  return [await titled(screen, calm), await part(screen, "Broken or late").count()];
}, [calm, 0]);
await cases.same("S-PORT-003-2", "on hold and ended are no fault of ours", async () => titled(await visit(state([...good(3), entry("knf", "on hold"), entry("old", "ended")])), calm), calm);
await cases.same("S-PORT-003-2", "nothing broken, but one waits", async () => titled(await visit(state([...good(3), entry("knf", "waiting")])), "Everything is all right. 1 thing waits for you."), "Everything is all right. 1 thing waits for you.");

const steps = (...states) => state(states.map((s, i) => entry("nbp", s, { step: ["", "bronze.load", "checks"][i], reason: `reason ${i}` })));
await cases.same("S-PORT-003-3", 'good, late, good => "Late"', async () => {
  const screen = await visit(steps("good", "late", "good"));
  const found = await titled(screen, "1 of 1 sources need a look");
  const row = plain(await part(screen, "Broken or late").getByRole("row").filter({ hasText: "nbp" }).innerText());
  return [found, row.includes("Late"), row.includes("reason 1"), await goods(screen)];
}, ["1 of 1 sources need a look", true, true, 0]);
await cases.same("S-PORT-003-3", "late, failed, good => Failed, counted once", async () => {
  const screen = await visit(steps("late", "failed", "good"));
  await titled(screen, "1 of 1 sources need a look");
  return part(screen, "Broken or late").getByText("Failed", { exact: true }).count();
}, 1);

await cases.same("S-PORT-003-3", "failed, on hold => on hold, which is no fault of ours", async () => titled(await visit(steps("failed", "on hold")), calm), calm);

const old = state(good(148), "2026-12-27T10:47:00Z");
await cases.same("S-PORT-003-4", 'made 11:47, now 14:47 => "Not known since 11:47", 0 green marks', async () => {
  const screen = await visit(old);
  const found = await titled(screen, "Not known since 11:47");
  return `"${found}", ${await goods(screen)} green marks`;
}, '"Not known since 11:47", 0 green marks');
await cases.same("S-PORT-003-4", "made the day before", async () => titled(await visit(state(good(3), "2026-12-26T10:47:00Z")), "Not known since 26 Dec, 11:47"), "Not known since 26 Dec, 11:47");
await cases.same("S-PORT-003-4", "a page that stays open gets old too", async () => {
  const screen = await visit(old, { now: "2026-12-27T13:30:00+01:00" });
  const before = await titled(screen, calm);
  await screen.clock.runFor(20 * 60_000);
  return [before, await titled(screen, "Not known since 11:47"), await goods(screen)];
}, [calm, "Not known since 11:47", 0]);

await cases.same("S-PORT-003-5", '503 => "Not known", last state 11:47', async () => {
  const files = { ...old };
  const screen = await visit(files, { now: "2026-12-27T12:30:00+01:00" });
  await titled(screen, calm);
  files[FILE] = BROKEN;
  await screen.page.reload();
  return [await titled(screen, "Not known since 11:47"), await goods(screen)];
}, ["Not known since 11:47", 0]);
for (const [words, content] of [["cannot be read", BROKEN], ["is not there", undefined], ["is cut", '{"made": "2026-12']])
  await cases.same("S-PORT-003-5", `the file ${words} and no state was ever seen`, async () => {
    const screen = await visit({ [FILE]: content });
    return [await titled(screen, "Not known"), await goods(screen), screen.errors];
  }, ["Not known", 0, []]);

await cases.same("S-PORT-003-6", "360 x 740 => verdict visible, no sideways scrolling", async () => {
  const screen = await visit(state(four), { width: 360, height: 740 });
  await titled(screen, "3 of 148 sources need a look");
  const { y, height } = await screen.page.locator("h1").boundingBox();
  const own = await screen.page.locator("table").evaluateAll((all) => all.some((t) => t.scrollWidth > t.clientWidth + 1));
  return { visible: y >= 0 && y + height <= 740, cut: await cutOff(screen.page), "a table to scroll sideways": own };
}, { visible: true, cut: [], "a table to scroll sideways": false });

await cases.same("S-PORT-003-1", "everyone can use it: no barrier that a script finds, and it fits a phone of 360 pixels", async () => barriers(await visit(state(four)), 360), []);
await cases.same("S-PORT-003-1", "the same while no answer has come: the page stands there and says that it waits", async () => barriers(await visit(state(four), { answers: silence })), []);
await cases.end();
