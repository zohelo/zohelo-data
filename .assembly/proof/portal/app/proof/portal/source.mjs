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

A function is a file like portal/app/functions/api/measures.js: export async function onRequestGet({ request, env }).
env.LAKEHOUSE.get("<path>") gives null when there is no such file, else an object with json(), text() and body; it throws
when the storage does not answer. The answer is JSON with "cache-control": "no-store". functions/_middleware.js has
checked the sign-in before, so a function does nothing for it.
*/
import { ask, Cases } from "../browser.mjs";
import { files } from '../worlds/portal_source.mjs';

const PROVES = ["portal/app/functions/api/source.js", "portal/app/src/sources/*"];

const cases = new Cases();

await cases.same("S-PORT-005-4", "the server asks the storage for no address made of an unknown name", async () => {
  const asked = [];
  await ask(`/api/source?name=${encodeURIComponent("../../secret")}`, { files }, {}, asked);
  return asked.filter((path) => path.includes("secret"));
}, []);
await cases.same("S-PORT-005-4", "the known one answers", async () => (await ask("/api/source?name=gus_bdl", { files })).status, 200);

await cases.end();
