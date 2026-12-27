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
*/
import { ask, barriers, BROKEN, Cases, mount, once, plain } from "../browser.mjs";

const PROVES = ["portal/app/src/runs/*", "portal/app/functions/api/runs.js", "portal/app/src/health/page.tsx"];

/** Weeks before the week of 21 December => a time on Tuesday 02:10 in Warsaw. */
const tuesday = (before, minutes = 0) => new Date(Date.parse("2026-12-22T01:10:00Z") - before * 7 * 86_400_000 + minutes * 60_000).toISOString().replace(".000", "");
const run = (source, before, result = "good", more = {}) => ({ run: `${100 + before}`, source, start: tuesday(before), end: tuesday(before, 30), result, reason: "", ...more });
const weekly = (source, results = {}) => Array.from({ length: 12 }, (_, before) => run(source, before, results[before] ?? "good"));
const step = (name, from, to, more = {}) => ({ run: "101", source: "nbp", step: name, start: tuesday(1, from), end: tuesday(1, to), result: "good", reason: "", files: 0, rows: 0, requests: 0, version: "abc", ...more });
const runs = [
  ...weekly("nbp", { 1: "failed" }),
  ...weekly("who", { 2: "not started", 3: "stopped by a person", 4: "stopped by the system" }),
  run("oecd", 0), run("oecd", 4), run("oecd", 8),
  ...["a", "b", "c", "d"].flatMap((s) => weekly(`calm_${s}`)),
];
const files = {
  "_control/health.json": { made: "2026-12-27T13:20:00Z", sources: [{ source: "nbp", step: "", state: "good", since: "2026-12-22T01:10:00Z", next_run: "", reason: "" }] },
  "_control/runs.json": { made: "2026-12-27T13:20:00Z", runs },
  "_control/runs/2026-12-15/101-landing.extract.json": step("landing.extract", 0, 12),
  "_control/runs/2026-12-15/101-bronze.load.json": step("bronze.load", 12, 16, { result: "failed", reason: "new column comment" }),
  "_control/runs/2026-12-15/1010-bronze.load.json": step("bronze.load", 12, 16, { run: "1010", source: "other" }),
  "_control/runs/2026-10-20/109-gold.publish.json": step("gold.publish", 0, 1, { run: "109", start: tuesday(9), end: tuesday(9, 1) }),
  "_control/runs/2026-10-20/109-silver_gold.build.json": step("silver_gold.build", 0, 0, { run: "109", start: tuesday(9, -1), end: tuesday(9, -0.8) }),
};

const cases = new Cases();
const first = once(() => mount({ page: "src/health/page.tsx", now: "2026-12-27T14:47:00+01:00", files }));
const part = ({ page }) => page.getByRole("region", { name: "Runs of the last 12 weeks" });
const row = (screen, source) => part(screen).getByRole("row").filter({ has: screen.page.getByText(source, { exact: true }) });
/** What the 12 cells of a source say after its name. */
const marks = async (screen, source) => {
  await row(screen, source).waitFor();
  return row(screen, source).getByRole("gridcell").evaluateAll((all, start) => all.map((c) => c.getAttribute("aria-label").replace(start, "")), `${source}, week of `);
};
const count = (list, word) => list.filter((m) => m.endsWith(`: ${word}`)).length;

await cases.same("S-PORT-004-1", "week 51 failed => 11 good, 1 failed, 12 marks", async () => {
  const screen = await first();
  const all = await marks(screen, "nbp");
  const drawn = await row(screen, "nbp").getByRole("gridcell").evaluateAll((cells) => cells.filter((c) => c.querySelector("svg, [data-state]")).length);
  return `${count(all, "Good")} good, ${count(all, "Failed")} failed, ${drawn} marks`;
}, "11 good, 1 failed, 12 marks");
await cases.same("S-PORT-004-1", "the failed one stands in the week of 14 December, the last week is that of today", async () => (await marks(await first(), "nbp")).slice(-3), ["7 Dec: Good", "14 Dec: Failed", "21 Dec: Good"]);
await cases.same("S-PORT-004-1", "the first week", async () => (await marks(await first(), "nbp"))[0], "5 Oct: Good");
await cases.same("S-PORT-004-1", "a run that did not start, one stopped by a person, one stopped by the system", async () => (await marks(await first(), "who")).slice(-5, -2), ["23 Nov: Failed", "30 Nov: On hold", "7 Dec: Late"]);
await cases.same("S-PORT-004-1", "two runs in a week show the worse one, and a week begins on Monday in Warsaw", async () => {
  const more = [run("nbp", 0), run("nbp", 0, "failed", { run: "7" }), run("nbp", 1, "good", { start: "2026-12-13T22:50:00Z" }), run("nbp", 1, "failed", { run: "8", start: "2026-12-13T23:10:00Z" })];
  return (await marks(await (await first()).again({ files: { ...files, "_control/runs.json": { runs: more } } }), "nbp")).slice(-3);
}, ["7 Dec: Good", "14 Dec: Failed", "21 Dec: Failed"]);
await cases.same("S-PORT-004-1", "6 of 7 sources, those with a fault first; the button shows all", async () => {
  const screen = await (await first()).again();
  const names = async () => (await part(screen).getByRole("rowheader").allInnerTexts()).map(plain);
  await row(screen, "nbp").waitFor();
  const before = await names();
  await part(screen).getByRole("button", { name: "Show all 7 sources" }).click();
  return [before, await names()];
}, [["nbp", "who", "calm_a", "calm_b", "calm_c", "calm_d"], ["nbp", "who", "calm_a", "calm_b", "calm_c", "calm_d", "oecd"]]);

const dialog = async (screen, source, week) => {
  await part(screen).getByRole("gridcell", { name: `${source}, week of ${week}` }).click();
  const box = screen.page.getByRole("dialog");
  await box.getByText(/took|stopped/).first().waitFor();
  return box;
};
await cases.same("S-PORT-004-2", 'bronze.load failed after 4 min => "Loading stopped after 4 minutes: new column comment." and a link', async () => {
  const box = await dialog(await first(), "nbp", "14 Dec");
  const text = plain(await box.innerText());
  return [text.includes("Loading stopped after 4 minutes: new column comment."), await box.getByRole("link", { name: "Log" }).getAttribute("href")];
}, [true, "https://github.com/zohelo/zohelo-data/actions/runs/101"]);
await cases.same("S-PORT-004-2", "all steps of this run in their order, with their times, and none of another run", async () => {
  const { page } = await first();
  const text = plain(await page.getByRole("dialog").innerText());
  return [["Fetching took 12 minutes.", "02:10", "02:22"].filter((w) => !text.includes(w)), text.indexOf("Fetching") < text.indexOf("Loading"), text.split("Loading").length - 1, await page.getByRole("dialog", { name: "nbp, 15 Dec" }).count()];
}, [[], true, 1, 1]);
await cases.same("S-PORT-004-2", "words for other steps and short times", async () => {
  const screen = await (await first()).again();
  const text = plain(await (await dialog(screen, "nbp", "19 Oct")).innerText());
  return ["Building took less than a minute.", "Publishing took 1 minute."].filter((w) => !text.includes(w));
}, []);
await cases.same("S-PORT-004-2", "the server reads nothing for a run or a date of another form", async () => {
  const asked = [];
  const status = [];
  for (const query of ["run=../x&date=2026-12-15", "run=77&date=..%2Fstate", "run=77"]) status.push((await ask(`/api/runs?${query}`, { files }, {}, asked)).status);
  return [status, asked];
}, [[400, 400, 400], []]);
await cases.same("S-PORT-004-2", "the runs cannot be read: this part says so, the rest stays", async () => {
  const screen = await (await first()).again({ files: { ...files, "_control/runs.json": BROKEN } });
  return [await screen.says("The runs could not be read."), await screen.says("Everything is all right. Nothing waits for you.")];
}, [true, true]);

await cases.same("S-PORT-004-3", "monthly source, 3 runs in 12 weeks => 9 empty, 3 marks", async () => {
  const screen = await (await first()).again();
  await part(screen).getByRole("button", { name: "Show all 7 sources" }).click();
  const all = await marks(screen, "oecd");
  const empty = await row(screen, "oecd").getByRole("gridcell").evaluateAll((cells) => cells.filter((c) => c.getAttribute("aria-label").endsWith(": no run planned") && !c.querySelector("svg, [data-state]")).length);
  return `${empty} empty, ${count(all, "Good")} marks`;
}, "9 empty, 3 marks");

/** The name of the cell in focus and whether the focus can be seen. */
const focus = ({ page }) => page.evaluate(() => {
  const e = document.activeElement;
  const look = getComputedStyle(e);
  return [e.getAttribute("aria-label"), (look.outlineStyle !== "none" && parseFloat(look.outlineWidth) >= 1) || look.boxShadow !== "none"];
});
const keyboard = once(async () => {
  const screen = await (await first()).again();
  await row(screen, "nbp").waitFor();
  for (let i = 0; i < 40; i++) {
    await screen.page.keyboard.press("Tab");
    if ((await focus(screen))[0]?.includes("week of")) break;
  }
  return screen;
});
await cases.same("S-PORT-004-4", "Tab reaches the first cell, and only one cell of the grid is a stop", async () => [await focus(await keyboard()), await part(await keyboard()).locator('[role="gridcell"][tabindex="0"]').count()], [["nbp, week of 5 Oct: Good", true], 1]);
await cases.same("S-PORT-004-4", "right, right, Enter => run of week 3 opens", async () => {
  const screen = await keyboard();
  await screen.page.keyboard.press("ArrowRight");
  await screen.page.keyboard.press("ArrowRight");
  const cell = await focus(screen);
  await screen.page.keyboard.press("Enter");
  await screen.page.getByRole("dialog", { name: "nbp, 20 Oct" }).getByText("Building took").waitFor();
  return cell;
}, ["nbp, week of 19 Oct: Good", true]);
await cases.same("S-PORT-004-4", "Escape leads back; down, left three times, up twice stops at the border", async () => {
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

await cases.same("S-PORT-004-1", "everyone can use the grid, and the page fits a phone of 360 pixels", async () => barriers(await (await first()).again(), 360), []);
await cases.end();
