/*
Scenario check of EXPL-024: find a measure. Approved picture: screens/list.png.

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
import { Cases } from "../browser.mjs";
import { line, soon } from "../explorer.mjs";
import { LIST, choose, count, items, shown, visit } from '../worlds/explorer_list.mjs';

const PROVES = ["portal/app/src/explorer/list/page.tsx", "portal/app/src/explorer/list/filters.ts", "portal/app/src/explorer/Frame.tsx", "portal/app/src/explorer/speed.yaml"];

const cases = new Cases();

await cases.same("S-EXPL-024-1", 'labour, county => "37 measures"', async () => {
  const screen = await visit();
  await choose(screen, "Subject", "labour");
  await choose(screen, "Area level", "county");
  const number = await soon(count(screen), "37 measures");
  const all = await shown(screen);
  return [number, all.length, all.every((t) => t.includes("Work"))];
}, ["37 measures", 37, true]);
await cases.same("S-EXPL-024-1", "search, publisher, how often and years; the address opens the same list", async () => {
  const screen = await visit();
  await screen.page.getByRole("searchbox", { name: "Search" }).fill("OTHER 1");
  await choose(screen, "Publisher", "Eurostat");
  await choose(screen, "How often", "month");
  await choose(screen, "From year", "2018");
  const here = await soon(count(screen), "11 measures");
  const address = new URL(screen.page.url());
  const there = await visit({ visit: address.pathname + address.search });
  const after = await visit({ visit: "/explorer?text=other&fromYear=2021" });
  return [here, await soon(count(there), "11 measures"), await soon(count(after), "0 measures")];
}, ["11 measures", "11 measures", "0 measures"]);
await cases.same("S-EXPL-024-1", "Polish signs are not needed, a long list grows on demand", async () => {
  const screen = await visit({ files: { [LIST]: { measures: [line("x", { name_en: "Płaca" }), ...Array.from({ length: 150 }, (_, n) => line(`m${n}`))] } } });
  await items(screen).first().waitFor();
  const before = await items(screen).count();
  await screen.page.getByRole("button", { name: "Show more" }).click();
  const after = await soon(() => items(screen).count(), 151);
  await screen.page.getByRole("searchbox", { name: "Search" }).fill("placa");
  return [before, after, await soon(count(screen), "1 measure")];
}, [100, 151, "1 measure"]);

await cases.same("S-EXPL-024-2", '0 => "No measure for these filters." and "Remove: county"', async () => {
  const screen = await visit();
  await choose(screen, "Subject", "economy");
  await choose(screen, "Area level", "county");
  const said = await screen.says("No measure for these filters.");
  await screen.page.getByRole("button", { name: "Remove: county" }).click();
  return [said, await soon(count(screen), "1 measure"), await screen.page.getByLabel("Subject", { exact: true }).evaluate((s) => s.selectedOptions[0].label)];
}, [true, "1 measure", "economy"]);

await cases.end();
