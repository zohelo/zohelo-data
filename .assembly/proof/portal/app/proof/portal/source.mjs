/*
Scenario check of PORT-005: the page of a source.

Written by the architect before the code. The parts:

  functions/api/source.js   onRequestGet({ request, env }), address /api/source?name=nbp_interest_rates. It reads from env.LAKEHOUSE:
                              06_published/portal/v1/catalogue.json   (.assembly/agreed/warehouse/catalogue/light_file.py)
                              _control/runs.json                      (.assembly/agreed/ops/runs/health.py)
                              _control/state/refused/<name>.json      (.assembly/agreed/ingestion/common/refused.py)
                              _control/share_in_gold.json             a list of what share() of
                                                                      .assembly/agreed/ingestion/common/share_in_gold.py answers
                            A file that cannot be read never hides the others: its part of the answer is marked. A refused-file
                            that is not there means no refused files. A name that is not in the catalogue is never used to build
                            an address in the storage; it may answer 404 with the nearest names.
  src/sources/page.tsx      page = { address: "/source/:name", name: "Source" }, not in the menu. h1 is name_en of the source.
                            A link "Health" leads back to /. Parts, each <section aria-label="...">:
      Publisher             publisher, description, a link "Publisher's page" (link)
      Terms                 terms, a link "Terms" (terms_link)
      Tables                a table with caption; per table: name without its layer as a link to /table/<name with layer>, "row",
                            the number of rows as 48,210,400, the day of "changed": 21 Dec
      Last write            the newest "changed" of its tables: 21 Dec, or "Nothing written yet."
      Freshness             released, newest data as 19 Dec, "late after 21 days", next run as 28 Dec, 02:10
      Last runs             the 10 newest: StateMark (as in PORT-004), 21 Dec, 02:10, how long: 2 h 14 min or 41 min, the reason,
                            a link "Log" to https://github.com/zohelo/zohelo-data/actions/runs/<run>. None: No run yet
      Refused files         per file: item, reason, day. None: No refused files
      Series in Gold        the "text" of the share. No entry for the source: Not counted yet
                            A part whose file cannot be read says:  Could not be read
                            No such source:  There is no source nbp_interest.  and up to 3 links with the nearest names, each
                            with a question mark:  nbp_interest_rates?
  src/sources/parts.tsx     the parts.
*/
import { ask, barriers, BROKEN, Cases, mount, once, plain, silence } from "../browser.mjs";

const PROVES = ["portal/app/src/sources/*", "portal/app/functions/api/source.js"];

const CATALOGUE = "06_published/portal/v1/catalogue.json";
const PARTS = ["Publisher", "Terms", "Tables", "Last write", "Freshness", "Last runs", "Refused files", "Series in Gold"];
const source = (name, more = {}) => ({ kind: "source", name, name_en: `Data of ${name}`, name_pl: name, description: "", publisher: "Somebody", terms: "Free use.", terms_link: "https://example.com/terms", link: "https://example.com/", state: "good", freshness: { released: "weekly", newest: "2026-12-19", late_after_days: 21, next_run: "2026-12-28T01:10:00Z" }, ...more });
const table = (name, sources, more = {}) => ({ kind: "table", name, name_en: name, sources, row: "one rate, day", rows: 1, dates: { data: "2026-12-19", checked: "2026-12-21", changed: "2026-12-17" }, state: "good", ...more });
const run = (n, more = {}) => ({ run: String(200 - n), source: "nbp_interest_rates", start: new Date(Date.parse("2026-12-21T01:10:00Z") - n * 86_400_000).toISOString(), end: new Date(Date.parse("2026-12-21T01:51:00Z") - n * 86_400_000).toISOString(), result: "good", reason: "", ...more });
const files = {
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

const cases = new Cases();
const first = once(() => mount({ page: "src/sources/page.tsx", visit: "/source/nbp_interest_rates", now: "2026-12-27T14:47:00+01:00", files }));
const visit = async (name, more = {}) => (await first()).again({ visit: `/source/${name}`, files: { ...files, ...more } });
/** The text of a part, after the page has arrived. */
const read = async (screen, name) => {
  await screen.page.getByRole("region", { name: "Terms", exact: true }).waitFor();
  return plain(await screen.page.getByRole("region", { name, exact: true }).innerText());
};
const lacks = async (screen, name, words) => {
  const text = await read(screen, name);
  const missing = words.filter((w) => !text.includes(w));
  return missing.length ? { missing, text } : [];
};
const href = async (screen, part, name) => screen.page.getByRole("region", { name: part, exact: true }).getByRole("link", { name }).first().getAttribute("href");

await cases.same("S-PORT-005-1", "/source/nbp_interest_rates => 8 parts, table nbp_policy_rates 390 rows", async () => {
  const screen = await first();
  await read(screen, "Terms");
  const there = [];
  for (const name of PARTS) there.push(await screen.page.getByRole("region", { name, exact: true }).count());
  const row = plain(await screen.page.getByRole("region", { name: "Tables" }).getByRole("row").filter({ hasText: "nbp_policy_rates" }).innerText());
  return [`${there.filter((n) => n === 1).length} parts`, /^(Good )?nbp_policy_rates one rate, day 390 21 Dec$/.test(row) || row, await screen.page.getByRole("heading", { level: 1 }).innerText()];
}, ["8 parts", true, "NBP interest rates"]);
await cases.same("S-PORT-005-1", "only its own tables, with large numbers and a link", async () => {
  const screen = await first();
  const tables = screen.page.getByRole("region", { name: "Tables" });
  return [await tables.getByRole("row").filter({ has: screen.page.getByRole("link") }).count(), await lacks(screen, "Tables", ["48,210,400"]), await href(screen, "Tables", "nbp_policy_rates")];
}, [2, [], "/table/silver.nbp_policy_rates"]);
await cases.same("S-PORT-005-1", "publisher and terms with their links", async () => {
  const screen = await first();
  return [await lacks(screen, "Publisher", ["National Bank of Poland", "Rates of the central bank."]), await lacks(screen, "Terms", ["Free use with credit."]), await href(screen, "Publisher", "Publisher's page"), await href(screen, "Terms", "Terms"), await screen.page.getByRole("link", { name: "Health", exact: true }).getAttribute("href")];
}, [[], [], "https://nbp.pl/en/", "https://nbp.pl/en/copyright/", "/"]);
await cases.same("S-PORT-005-1", "last write and freshness", async () => [await lacks(await first(), "Last write", ["21 Dec"]), await lacks(await first(), "Freshness", ["weekly", "19 Dec", "late after 21 days", "28 Dec, 02:10"])], [[], []]);
await cases.same("S-PORT-005-1", "the last 10 of 12 runs, those of other sources not", async () => {
  const screen = await first();
  const runs = screen.page.getByRole("region", { name: "Last runs" });
  const text = await read(screen, "Last runs");
  return [await runs.getByRole("link", { name: "Log" }).count(), ["21 Dec, 02:10", "2 h 14 min", "41 min", "Failed", "page 503"].filter((w) => !text.includes(w)), await href(screen, "Last runs", "Log"), text.includes("11 Dec")];
}, [10, [], "https://github.com/zohelo/zohelo-data/actions/runs/200", false]);
await cases.same("S-PORT-005-1", "refused files and the share in Gold", async () => [await lacks(await first(), "Refused files", ["rates_archive", "column added: comment", "24 Dec"]), await lacks(await first(), "Series in Gold", ["97 percent, left out: 3 (text, not a number)"])], [[], []]);

await cases.same("S-PORT-005-2", 'new source => "No run yet"', async () => {
  const screen = await visit("quiet_one");
  return [await lacks(screen, "Last runs", ["No run yet"]), await lacks(screen, "Refused files", ["No refused files"]), await lacks(screen, "Last write", ["Nothing written yet."]), await lacks(screen, "Series in Gold", ["Not counted yet"])];
}, [[], [], [], []]);

const unreadable = async (screen) => {
  const found = [];
  await read(screen, "Refused files");
  for (const name of PARTS) if ((await read(screen, name)).includes("Could not be read")) found.push(name);
  return found;
};
await cases.same("S-PORT-005-3", 'refused files: 503 => "Could not be read" there, 7 parts shown', async () => {
  const broken = await unreadable(await visit("nbp_interest_rates", { "_control/state/refused/nbp_interest_rates.json": BROKEN }));
  return `"Could not be read" in ${broken}, ${PARTS.length - broken.length} parts shown`;
}, '"Could not be read" in Refused files, 7 parts shown');
await cases.same("S-PORT-005-3", "the runs and the shares", async () => unreadable(await visit("nbp_interest_rates", { "_control/runs.json": BROKEN, "_control/share_in_gold.json": BROKEN })), ["Last runs", "Series in Gold"]);
await cases.same("S-PORT-005-3", "the catalogue: what is known from the records is still shown", async () => {
  const screen = await visit("nbp_interest_rates", { [CATALOGUE]: BROKEN });
  return [await unreadable(screen), await lacks(screen, "Last runs", ["page 503"])];
}, [["Publisher", "Terms", "Tables", "Last write", "Freshness"], []]);

await cases.same("S-PORT-005-4", '/source/nbp_interest => "nbp_interest_rates?"', async () => {
  const screen = await visit("nbp_interest");
  const says = await screen.says("There is no source nbp_interest.");
  const near = screen.page.getByRole("link", { name: /\?$/ });
  return [says, plain(await near.first().innerText()), await near.first().getAttribute("href"), (await near.count()) <= 3];
}, [true, "nbp_interest_rates?", "/source/nbp_interest_rates", true]);
await cases.same("S-PORT-005-4", "a mistyped name", async () => {
  const screen = await visit("gus_bld");
  await screen.says("There is no source gus_bld.");
  return plain(await screen.page.getByRole("link", { name: /\?$/ }).first().innerText());
}, "gus_bdl?");
await cases.same("S-PORT-005-4", "the server asks the storage for no address made of an unknown name", async () => {
  const asked = [];
  await ask(`/api/source?name=${encodeURIComponent("../../secret")}`, { files }, {}, asked);
  return asked.filter((path) => path.includes("secret"));
}, []);
await cases.same("S-PORT-005-4", "the known one answers", async () => (await ask("/api/source?name=gus_bdl", { files })).status, 200);

await cases.same("S-PORT-005-1", "everyone can use it: no barrier that a script finds", async () => barriers(await first()), []);
await cases.same("S-PORT-005-1", "the same while no answer has come: the page stands there and says that it waits", async () => barriers(await (await first()).again({ answers: silence })), []);
await cases.end();
