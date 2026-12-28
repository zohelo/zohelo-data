/*
What the checks of PORT-005 and its other parts build: the given data and how a page is read.

Written by the architect before the code; it holds no case itself.
*/

import { mount, once, plain } from "../browser.mjs";

export const CATALOGUE = "06_published/portal/v1/catalogue.json";
export const PARTS = ["Publisher", "Terms", "Tables", "Last write", "Freshness", "Last runs", "Refused files", "Series in Gold"];
export const source = (name, more = {}) => ({ kind: "source", name, name_en: `Data of ${name}`, name_pl: name, description: "", publisher: "Somebody", terms: "Free use.", terms_link: "https://example.com/terms", link: "https://example.com/", state: "good", freshness: { released: "weekly", newest: "2026-12-19", late_after_days: 21, next_run: "2026-12-28T01:10:00Z" }, ...more });
export const table = (name, sources, more = {}) => ({ kind: "table", name, name_en: name, sources, row: "one rate, day", rows: 1, dates: { data: "2026-12-19", checked: "2026-12-21", changed: "2026-12-17" }, state: "good", ...more });
export const run = (n, more = {}) => ({ run: String(200 - n), source: "nbp_interest_rates", start: new Date(Date.parse("2026-12-21T01:10:00Z") - n * 86_400_000).toISOString(), end: new Date(Date.parse("2026-12-21T01:51:00Z") - n * 86_400_000).toISOString(), result: "good", reason: "", ...more });
export const files = {
  [CATALOGUE]: {
    made: "2026-12-27T03:42:00Z",
    entries: [
      source("nbp_interest_rates", { name_en: "NBP interest rates", publisher: "National Bank of Poland", description: "Rates of the central bank.", terms: "Free use with credit.", terms_link: "https://nbp.pl/en/copyright/", link: "https://nbp.pl/en/" }),
      source("nbp_exchange_rates"),
      source("gus_bdl"),
      source("quiet_one"),
      table("silver.nbp_policy_rates", ["nbp_interest_rates"], { rows: 390, dates: { data: "2026-12-19", checked: "2026-12-21", changed: "2026-12-21" } }),
      table("gold.fact_rates_daily", ["gus_bdl", "nbp_interest_rates"], { rows: 48210400 }),
      table("silver.bdl_values", ["gus_bdl"]),
      { kind: "column", name: "silver.nbp_policy_rates.value", table: "silver.nbp_policy_rates", type: "number" },
    ],
  },
  "_control/runs.json": {
    made: "2026-12-27T13:20:00Z",
    runs: [run(0, { end: "2026-12-21T03:24:00Z" }), { ...run(0), source: "gus_bdl", run: "999" }, run(1, { result: "failed", reason: "page 503" }), ...Array.from({ length: 10 }, (_, i) => run(i + 2))],
  },
  "_control/state/refused/nbp_interest_rates.json": { source: "nbp_interest_rates", state: "late", reason: "newest file refused", files: [{ item: "rates_archive", file: "a.json", reason: "column added: comment", date: "2026-12-24" }] },
  "_control/share_in_gold.json": [{ source: "gus_bdl", percent: 50, text: "50 percent" }, { source: "nbp_interest_rates", percent: 97, text: "97 percent, left out: 3 (text, not a number)" }],
};
export const first = once(() => mount({ page: "src/sources/page.tsx", visit: "/source/nbp_interest_rates", now: "2026-12-27T14:47:00+01:00", files }));
export const visit = async (name, more = {}) => (await first()).again({ visit: `/source/${name}`, files: { ...files, ...more } });
/** The text of a part, after the page has arrived. */
export const read = async (screen, name) => {
  await screen.page.getByRole("region", { name: "Terms", exact: true }).waitFor();
  return plain(await screen.page.getByRole("region", { name, exact: true }).innerText());
};
export const lacks = async (screen, name, words) => {
  const text = await read(screen, name);
  const missing = words.filter((w) => !text.includes(w));
  return missing.length ? { missing, text } : [];
};
export const href = async (screen, part, name) => screen.page.getByRole("region", { name: part, exact: true }).getByRole("link", { name }).first().getAttribute("href");

export const unreadable = async (screen) => {
  const found = [];
  await read(screen, "Refused files");
  for (const name of PARTS) if ((await read(screen, name)).includes("Could not be read")) found.push(name);
  return found;
};
