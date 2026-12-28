/*
Scenario check of PORT-039: the page of a source.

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
import { Cases } from "../browser.mjs";
import { first, href, lacks, read, visit } from '../worlds/portal_source.mjs';

const PROVES = ["portal/app/src/sources/page.tsx", "portal/app/src/sources/parts.tsx", "portal/app/src/sources/*", "portal/app/functions/api/source.js"];

const cases = new Cases();

await cases.same("S-PORT-039-1", "the last 10 of 12 runs, those of other sources not", async () => {
  const screen = await first();
  const runs = screen.page.getByRole("region", { name: "Last runs" });
  const text = await read(screen, "Last runs");
  return [await runs.getByRole("link", { name: "Log" }).count(), ["21 Dec, 02:10", "2 h 14 min", "41 min", "Failed", "page 503"].filter((w) => !text.includes(w)), await href(screen, "Last runs", "Log"), text.includes("11 Dec")];
}, [10, [], "https://github.com/zohelo/zohelo-data/actions/runs/200", false]);
await cases.same("S-PORT-039-1", "refused files and the share in Gold", async () => [await lacks(await first(), "Refused files", ["rates_archive", "column added: comment", "24 Dec"]), await lacks(await first(), "Series in Gold", ["97 percent, left out: 3 (text, not a number)"])], [[], []]);

await cases.same("S-PORT-039-2", 'new source => "No run yet"', async () => {
  const screen = await visit("quiet_one");
  return [await lacks(screen, "Last runs", ["No run yet"]), await lacks(screen, "Refused files", ["No refused files"]), await lacks(screen, "Last write", ["Nothing written yet."]), await lacks(screen, "Series in Gold", ["Not counted yet"])];
}, [[], [], [], []]);

await cases.end();
