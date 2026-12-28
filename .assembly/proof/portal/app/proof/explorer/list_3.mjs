/*
Scenario check of EXPL-025: find a measure. Approved picture: screens/list.png.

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
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { APP, Cases } from "../browser.mjs";
import { line } from "../explorer.mjs";
import { LIST, visit } from '../worlds/explorer_list.mjs';

const PROVES = ["portal/app/src/explorer/list/page.tsx", "portal/app/src/explorer/speed.yaml", "portal/app/src/explorer/list/filters.ts", "portal/app/src/explorer/Frame.tsx"];

const cases = new Cases();

await cases.same("S-EXPL-025-3", "100 openings => 95th: 2 s or less", async () => {
  const many = Array.from({ length: 8000 }, (_, n) => line(`gus_bdl:P${n}`, { name_en: `Persons by kind of work, group ${n}`, name_pl: `Osoby według rodzaju pracy, grupa ${n}` }));
  const { page, context } = await visit({ files: { [LIST]: { measures: many } }, visit: "/robots.txt" });
  const net = await context.newCDPSession(page);
  await net.send("Network.enable");
  await net.send("Network.emulateNetworkConditions", { offline: false, latency: 20, downloadThroughput: 6_250_000, uploadThroughput: 6_250_000 });
  const address = new URL("/explorer", page.url()).href;
  const times = [];
  for (let n = 0; n < 100; n++) {
    const from = performance.now();
    await page.goto(address, { waitUntil: "commit" });
    await page.getByRole("list", { name: "Measures" }).getByRole("listitem").first().waitFor();
    times.push((performance.now() - from) / 1000);
  }
  const slow = times.sort((a, b) => a - b)[94];
  return slow <= 2 ? "95th: 2 s or less" : `95th: ${slow.toFixed(1)} s`;
}, "95th: 2 s or less");
await cases.same("S-EXPL-025-3", "it is measured every week", () => {
  const file = join(APP, "src/explorer/speed.yaml");
  const text = existsSync(file) ? readFileSync(file, "utf8") : "";
  return [/address: *["']?\/explorer["']?\s/.test(text), text.includes(LIST)];
}, [true, true]);

await cases.end();
