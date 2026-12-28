/*
Scenario check of PORT-038: the page of a source.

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
import { Cases, plain } from "../browser.mjs";
import { PARTS, first, href, lacks, read } from '../worlds/portal_source.mjs';

const PROVES = ["portal/app/src/sources/page.tsx", "portal/app/src/sources/parts.tsx", "portal/app/src/sources/*", "portal/app/functions/api/source.js"];

const cases = new Cases();

await cases.same("S-PORT-038-1", "/source/nbp_interest_rates => 8 parts, table nbp_policy_rates 390 rows", async () => {
  const screen = await first();
  await read(screen, "Terms");
  const there = [];
  for (const name of PARTS) there.push(await screen.page.getByRole("region", { name, exact: true }).count());
  const row = plain(await screen.page.getByRole("region", { name: "Tables" }).getByRole("row").filter({ hasText: "nbp_policy_rates" }).innerText());
  return [`${there.filter((n) => n === 1).length} parts`, /^(Good )?nbp_policy_rates one rate, day 390 21 Dec$/.test(row) || row, await screen.page.getByRole("heading", { level: 1 }).innerText()];
}, ["8 parts", true, "NBP interest rates"]);
await cases.same("S-PORT-038-1", "only its own tables, with large numbers and a link", async () => {
  const screen = await first();
  const tables = screen.page.getByRole("region", { name: "Tables" });
  return [await tables.getByRole("row").filter({ has: screen.page.getByRole("link") }).count(), await lacks(screen, "Tables", ["48,210,400"]), await href(screen, "Tables", "nbp_policy_rates")];
}, [2, [], "/table/silver.nbp_policy_rates"]);
await cases.same("S-PORT-038-1", "publisher and terms with their links", async () => {
  const screen = await first();
  return [await lacks(screen, "Publisher", ["National Bank of Poland", "Rates of the central bank."]), await lacks(screen, "Terms", ["Free use with credit."]), await href(screen, "Publisher", "Publisher's page"), await href(screen, "Terms", "Terms"), await screen.page.getByRole("link", { name: "Health", exact: true }).getAttribute("href")];
}, [[], [], "https://nbp.pl/en/", "https://nbp.pl/en/copyright/", "/"]);
await cases.same("S-PORT-038-1", "last write and freshness", async () => [await lacks(await first(), "Last write", ["21 Dec"]), await lacks(await first(), "Freshness", ["weekly", "19 Dec", "late after 21 days", "28 Dec, 02:10"])], [[], []]);

await cases.end();
