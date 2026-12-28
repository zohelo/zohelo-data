/*
What the checks of PORT-004 and its other parts build: the given data and how a page is read.

Written by the architect before the code; it holds no case itself.
*/

import { mount, once } from "../browser.mjs";

/** Weeks before the week of 21 December => a time on Tuesday 02:10 in Warsaw. */
export const tuesday = (before, minutes = 0) => new Date(Date.parse("2026-12-22T01:10:00Z") - before * 7 * 86_400_000 + minutes * 60_000).toISOString().replace(".000", "");
export const run = (source, before, result = "good", more = {}) => ({ run: `${100 + before}`, source, start: tuesday(before), end: tuesday(before, 30), result, reason: "", ...more });
export const weekly = (source, results = {}) => Array.from({ length: 12 }, (_, before) => run(source, before, results[before] ?? "good"));
export const step = (name, from, to, more = {}) => ({ run: "101", source: "nbp", step: name, start: tuesday(1, from), end: tuesday(1, to), result: "good", reason: "", files: 0, rows: 0, requests: 0, version: "abc", ...more });
export const runs = [
  ...weekly("nbp", { 1: "failed" }),
  ...weekly("who", { 2: "not started", 3: "stopped by a person", 4: "stopped by the system" }),
  run("oecd", 0), run("oecd", 4), run("oecd", 8),
  ...["a", "b", "c", "d"].flatMap((s) => weekly(`calm_${s}`)),
];
export const files = {
  "_control/health.json": { made: "2026-12-27T13:20:00Z", sources: [{ source: "nbp", step: "", state: "good", since: "2026-12-22T01:10:00Z", next_run: "", reason: "" }] },
  "_control/runs.json": { made: "2026-12-27T13:20:00Z", runs },
  "_control/runs/2026-12-15/101-landing.extract.json": step("landing.extract", 0, 12),
  "_control/runs/2026-12-15/101-bronze.load.json": step("bronze.load", 12, 16, { result: "failed", reason: "new column comment" }),
  "_control/runs/2026-12-15/1010-bronze.load.json": step("bronze.load", 12, 16, { run: "1010", source: "other" }),
  "_control/runs/2026-10-20/109-gold.publish.json": step("gold.publish", 0, 1, { run: "109", start: tuesday(9), end: tuesday(9, 1) }),
  "_control/runs/2026-10-20/109-silver_gold.build.json": step("silver_gold.build", 0, 0, { run: "109", start: tuesday(9, -1), end: tuesday(9, -0.8) }),
};
export const first = once(() => mount({ page: "src/health/page.tsx", now: "2026-12-27T14:47:00+01:00", files }));
export const part = ({ page }) => page.getByRole("region", { name: "Runs of the last 12 weeks" });
export const row = (screen, source) => part(screen).getByRole("row").filter({ has: screen.page.getByText(source, { exact: true }) });
/** What the 12 cells of a source say after its name. */
export const marks = async (screen, source) => {
  await row(screen, source).waitFor();
  return row(screen, source).getByRole("gridcell").evaluateAll((all, start) => all.map((c) => c.getAttribute("aria-label").replace(start, "")), `${source}, week of `);
};
export const count = (list, word) => list.filter((m) => m.endsWith(`: ${word}`)).length;

export const dialog = async (screen, source, week) => {
  await part(screen).getByRole("gridcell", { name: `${source}, week of ${week}` }).click();
  const box = screen.page.getByRole("dialog");
  await box.getByText(/took|stopped/).first().waitFor();
  return box;
};

/** The name of the cell in focus and whether the focus can be seen. */
export const focus = ({ page }) => page.evaluate(() => {
  const e = document.activeElement;
  const look = getComputedStyle(e);
  return [e.getAttribute("aria-label"), (look.outlineStyle !== "none" && parseFloat(look.outlineWidth) >= 1) || look.boxShadow !== "none"];
});
export const keyboard = once(async () => {
  const screen = await (await first()).again();
  await row(screen, "nbp").waitFor();
  for (let i = 0; i < 40; i++) {
    await screen.page.keyboard.press("Tab");
    if ((await focus(screen))[0]?.includes("week of")) break;
  }
  return screen;
});
