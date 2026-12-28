/*
Scenario check of EXPL-026: find a measure. Approved picture: screens/list.png.

Written by the architect before the code. The parts:

  src/explorer/list/filters.ts   the names of .assembly/agreed/portal/app/src/explorer/list/filters.ts. loadMeasures() asks GET /api/measures.
      The text is looked for in id, name and publisher, small letters, without the Polish signs ("plac" finds "Płaca").
      toAddress gives "?text=...&subject=...", only what is chosen, "" for nothing.
  src/explorer/Frame.tsx         export default function Frame({ children }): what every page of the explorer has around its content.
  src/explorer/list/page.tsx     page = { address: "/explorer", name: "Explorer", menu: 4 }, inside <Frame>.
      h1                Find a measure
      a searchbox "Search", then select fields with visible labels, "Any" first, their choices from the lines:
                        Subject, Publisher, Area level (country, voivodeship, county, commune), How often (year, quarter, month, week, day),
                        From year, To year (a measure stays when its years overlap)
      number            "37 measures", "1 measure"; in an element with role="status"
      list              <ul aria-label="Measures">, published KPIs first and marked "KPI", then by name. A line has the name, unit,
                        publisher, how often, area levels, years "2003 to 2025" and the link "Open" (aria-label "Open <name>") to
                        /explorer/m/<id> (encodeURIComponent). At most 100 lines are drawn, then the button "Show more".
      nothing found     "No measure for these filters." and the button "Remove: <what was chosen last>", for example "Remove: county"
      no list           <Message what="The list could not be loaded." onRetry>;  while it loads <Waiting>
      The filters stand in the address (replace, not a new entry of the history), and an address opens with them.
  src/explorer/speed.yaml        the address /explorer with 06_published/portal/v1/measures.json (the form: .assembly/agreed/portal/app/src/health/measure.py)
*/
import { barriers, Cases, silence } from "../browser.mjs";

import { visit } from '../worlds/explorer_list.mjs';

const PROVES = ["portal/app/src/explorer/Frame.tsx", "portal/app/src/explorer/list/page.tsx", "portal/app/src/explorer/list/filters.ts", "portal/app/src/explorer/speed.yaml"];

const cases = new Cases();

await cases.same("S-EXPL-026-1", "everyone can use it: no barrier that a script finds", async () => barriers(await visit(), 360), []);
await cases.same("S-EXPL-026-1", "the same while no answer has come", async () => barriers(await visit({ answers: silence })), []);
await cases.end();
