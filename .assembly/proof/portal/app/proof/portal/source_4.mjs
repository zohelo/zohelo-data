/*
Scenario check of PORT-040: the page of a source.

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
import { BROKEN, Cases } from "../browser.mjs";
import { CATALOGUE, PARTS, lacks, unreadable, visit } from '../worlds/portal_source.mjs';

const PROVES = ["portal/app/src/sources/page.tsx", "portal/app/functions/api/source.js", "portal/app/src/sources/*"];

const cases = new Cases();
await cases.same("S-PORT-040-3", 'refused files: 503 => "Could not be read" there, 7 parts shown', async () => {
  const broken = await unreadable(await visit("nbp_interest_rates", { "_control/state/refused/nbp_interest_rates.json": BROKEN }));
  return `"Could not be read" in ${broken}, ${PARTS.length - broken.length} parts shown`;
}, '"Could not be read" in Refused files, 7 parts shown');
await cases.same("S-PORT-040-3", "the runs and the shares", async () => unreadable(await visit("nbp_interest_rates", { "_control/runs.json": BROKEN, "_control/share_in_gold.json": BROKEN })), ["Last runs", "Series in Gold"]);
await cases.same("S-PORT-040-3", "the catalogue: what is known from the records is still shown", async () => {
  const screen = await visit("nbp_interest_rates", { [CATALOGUE]: BROKEN });
  return [await unreadable(screen), await lacks(screen, "Last runs", ["page 503"])];
}, [["Publisher", "Terms", "Tables", "Last write", "Freshness"], []]);

await cases.end();
