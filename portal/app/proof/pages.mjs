/*
The pages of the portal with their states, for the checks that open all of them (PORT-014, PORT-015) and for
a11y/a11y.config.mjs. It stands directly in the folder proof, so it is a tool and no check.

  PAGES     six pages: { name, address }. A page that is not written yet shows the page of an unknown address.
  STATES    full, empty, waiting (no answer comes) and failed (every answer is 503)
  address(page, state)    the address with the state in it: /health/cost?state=full
  show(page)              gives a page of Playwright, opened at such an address, the answers of that state and the clock of NOW, and
                          loads it again. Ends when the page has settled: the engine runs, nothing is loading.
  FILES     the storage of the state "full"
*/
import { ask } from "./browser.mjs";
import { LANDING, storage } from "./lakehouse.mjs";

export const NOW = "2026-12-27T13:47:00Z";
export const STATES = ["full", "empty", "waiting", "failed"];
export const PAGES = [
  { name: "Health", address: "/" },
  { name: "Storage and cost", address: "/health/cost" },
  { name: "Source", address: "/source/nbp_interest_rates" },
  { name: "Table", address: "/table/gold.fact_prices_monthly" },
  { name: "SQL", address: "/sql" },
  { name: "Unknown address", address: "/nothing-here" },
];
export const address = (page, state) => `${page.address}?state=${state}`;

const entry = (source, state = "good", more = {}) => ({ source, step: "", state, since: "2026-12-20T01:10:00Z", last_good: "2026-12-20T01:10:00Z", next_run: "2026-12-28T01:10:00Z", reason: "", ...more });
const run = (n, source, more = {}) => ({ run: String(200 - n), source, start: new Date(Date.parse("2026-12-26T01:10:00Z") - n * 86_400_000).toISOString(), end: new Date(Date.parse("2026-12-26T01:51:00Z") - n * 86_400_000).toISOString(), result: "good", reason: "", ...more });
const table = (name, more = {}) => ({ kind: "table", name, name_en: "Prices, monthly", description: "Prices of goods and services.", row: "one value per indicator, area, month and source", rows: 18204551, sources: ["nbp_interest_rates"], publisher: "Statistics Poland", terms: "Free use with credit.", state: "good", dates: { data: "2026-12-19", checked: "2026-12-21", changed: "2026-12-20" }, checks: { passed: 14, run: "2026-12-21T02:24:00Z", failed: [{ name: "fact_grain", text: "3 values twice", since: "2026-12-26" }] }, ...more });
const cost = { storage_gb: 140, requests: 412300, requests_cloudflare: 420000, minutes: 3660, by_cause: { "Loading of files": 121000, "Build of tables": 250000 }, cost_usd: 1.95 };
export const FILES = storage({
  "_control/health.json": {
    made: "2026-12-27T13:20:00Z",
    newest_record: "2026-12-27T13:20:00Z",
    sources: [entry("nbp_interest_rates", "late", { reason: "newest file refused" }), entry("knf", "waiting", { reason: "Download one file by hand.", next_run: "" }), entry("gus_bdl", "failed", { reason: "page 503", next_run: "" }), entry("eurostat"), entry("old", "ended"), entry("gleif", "on hold")],
    quiet: { days: 7, goal: 14, last_break: "2026-12-20" },
  },
  "_control/runs.json": { made: "2026-12-27T13:20:00Z", runs: ["nbp_interest_rates", "gus_bdl"].flatMap((source) => [run(0, source), run(1, source, { result: "failed", reason: "page 503" }), run(2, source)]) },
  "_control/speed.json": { months: [{ month: "2026-12", checks: 1000, failed: 4 }], speed: [{ address: "/", seconds: 1.7, measured: "2026-12-27" }] },
  "_control/cost/2026-12.json": { ...cost, storage_usd: 1.95, forecast_usd: 2, notes: [], before: { ...cost, cost_usd: 1.8, requests: 380000 } },
  "_control/state/refused/nbp_interest_rates.json": { source: "nbp_interest_rates", state: "late", reason: "newest file refused", files: [{ item: "rates_archive", file: "a.json", reason: "column added: comment", date: "2026-12-24" }] },
  "_control/share_in_gold.json": [{ source: "nbp_interest_rates", percent: 97, text: "97 percent, left out: 3 (text, not a number)" }],
  "06_published/portal/v1/catalogue.json": {
    made: "2026-12-27T03:42:00Z",
    steps: [["source:nbp_interest_rates", "gold.fact_prices_monthly"]],
    entries: [
      { kind: "source", name: "nbp_interest_rates", name_en: "NBP interest rates", publisher: "National Bank of Poland", description: "Rates of the central bank.", terms: "Free use with credit.", terms_link: "https://nbp.pl/en/copyright/", link: "https://nbp.pl/en/", state: "late", dates: { data: "2026-12-19", checked: "2026-12-21", changed: "2026-12-20" } },
      table("gold.fact_prices_monthly"),
      { kind: "column", name: "gold.fact_prices_monthly.value", table: "gold.fact_prices_monthly", type: "number", description: "The value", empty: 0.0213 },
    ],
  },
});
/** Nothing is there yet, but every list can be read. */
const EMPTY = { "_control/health.json": { made: "2026-12-27T13:20:00Z", sources: [], quiet: null }, "_control/runs.json": { made: "2026-12-27T13:20:00Z", runs: [] }, "06_published/portal/v1/catalogue.json": { made: "2026-12-27T03:42:00Z", entries: [], steps: [] } };

const full = { files: FILES, landing: LANDING };
const empty = { files: { ...storage(), ...EMPTY }, landing: {} };

export async function show(page) {
  const state = new URL(page.url()).searchParams.get("state") ?? "full";
  await page.clock.install({ time: new Date(NOW) });
  if (state === "waiting")
    await page.addInitScript(() => {
      const real = window.fetch;
      window.fetch = (what, how) => (new URL(what?.url ?? what, location.href).pathname.startsWith("/api/") ? new Promise(() => undefined) : real(what, how));
    });
  await page.route(
    (url) => url.pathname.startsWith("/api/"),
    async (route) => {
      if (state === "failed") return route.fulfill({ status: 503, contentType: "application/json", body: '{"error":"the state could not be read"}' });
      const { pathname, search, host } = new URL(route.request().url());
      const answer = await ask(pathname + search, state === "empty" ? empty : full, { method: route.request().method(), headers: route.request().headers() });
      const body = Buffer.from(await answer.arrayBuffer());
      const headers = Object.fromEntries([...answer.headers].filter(([h]) => h !== "content-length"));
      return route.fulfill({ status: answer.status, headers, body: /json/.test(headers["content-type"] ?? "") ? body.toString("utf8").replaceAll("https://data.zohelo.com/", `http://${host}/`) : body });
    }
  );
  await page.reload({ waitUntil: "networkidle", timeout: 30_000 });
  await page.getByRole("navigation", { name: "Pages" }).waitFor({ timeout: 15_000 });
  await page.waitForFunction(() => !/Initializing DuckDB/.test(document.body.innerText), undefined, { timeout: 30_000 });
  if (state !== "waiting") await page.waitForFunction(() => !document.querySelector("[aria-busy=true]"), undefined, { timeout: 15_000 });
  // A note that comes and goes is gone before anything is measured.
  await page.waitForFunction(() => !document.querySelector("[data-sonner-toast]"), undefined, { timeout: 30_000 });
}
