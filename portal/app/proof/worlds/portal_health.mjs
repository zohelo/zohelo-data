/*
What the checks of PORT-003 and its other parts build: the given data and how a page is read.

Written by the architect before the code; it holds no case itself.
*/

import { mount, once, plain } from "../browser.mjs";

export const FILE = "_control/health.json";
export const entry = (source, state = "good", more = {}) => ({ source, step: "", state, since: "2026-12-20T01:10:00Z", last_good: "2026-12-20T01:10:00Z", next_run: "2026-12-28T01:10:00Z", reason: "", ...more });
export const good = (count) => Array.from({ length: count }, (_, i) => entry(`source_${i + 1}`));
export const state = (sources, made = "2026-12-27T13:20:00Z") => ({ [FILE]: { made, newest_record: made, sources, quiet: { days: 7, goal: 14, last_break: "2026-12-20" } } });
export const four = [
  ...good(144),
  entry("knf", "waiting", { since: "2026-12-22T09:00:00Z", reason: "Download one file by hand.", next_run: "" }),
  entry("ted_notices", "late", { since: "2026-12-15T09:00:00Z", reason: "newest file refused" }),
  entry("mrpips", "late", { since: "2026-11-22T09:00:00Z", reason: "No new data for 50 days." }),
  entry("gus_bdl", "failed", { since: "2026-12-24T01:10:00Z", reason: "page 503", next_run: "" }),
];
export const cost = `export const page = { address: "/health/cost", name: "Storage and cost" }; export default () => <h1>Cost</h1>;`;
export const open = (files, more = {}) => mount({ page: "src/health/page.tsx", now: "2026-12-27T14:47:00+01:00", files, extra: { "health/cost/page.tsx": cost }, ...more });
export const first = once(() => open(state(four)));
export const visit = async (files, more) => (await first()).again({ files, ...more });
export const title = async (screen) => {
  await screen.page.locator("h1").first().waitFor();
  return plain(await screen.page.locator("h1").first().innerText());
};
/** Waits for the title, so that what is loaded has arrived; a wrong one is answered as it is. */
export const titled = async (screen, words) => {
  await screen.page.getByRole("heading", { level: 1, name: words, exact: true }).waitFor().catch(() => undefined);
  return title(screen);
};
export const part = (screen, name) => screen.page.getByRole("region", { name, exact: true });
export const goods = async ({ page }) => page.getByText("Good", { exact: true }).count();

export const calm = "Everything is all right. Nothing waits for you.";

export const steps = (...states) => state(states.map((s, i) => entry("nbp", s, { step: ["", "bronze.load", "checks"][i], reason: `reason ${i}` })));

export const old = state(good(148), "2026-12-27T10:47:00Z");
