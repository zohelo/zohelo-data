/*
Scenario check of EXPL-004: find a measure. Approved picture: screens/list.png.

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
import { BROKEN, Cases } from "../browser.mjs";
import { soon } from "../explorer.mjs";
import { LIST, count, items, lines, shown, visit } from '../worlds/explorer_list.mjs';

const PROVES = ["portal/app/src/explorer/list/filters.ts", "portal/app/src/explorer/list/page.tsx", "portal/app/src/explorer/Frame.tsx", "portal/app/src/explorer/speed.yaml"];

const cases = new Cases();

await cases.same("S-EXPL-004-1", "KPIs first, then by name, with what a line says", async () => {
  const screen = await visit();
  await items(screen).first().waitFor();
  const all = await shown(screen);
  const link = await items(screen).first().getByRole("link", { name: "Open Population", exact: true }).getAttribute("href");
  return [all.slice(0, 2).map((t) => t.includes("KPI")), all[0].includes("Population"), all[2].includes("KPI"), ["Births by age", "persons", "GUS", "year", "2003 to 2025"].filter((w) => !all[2].includes(w)), link];
}, [[true, true], true, false, [], "/explorer/m/population"]);

await cases.same("S-EXPL-004-4", '503 => "The list could not be loaded." and "Try again"', async () => {
  let broken = true;
  const files = { [LIST]: { measures: lines } };
  const screen = await visit({ files, answers: (path) => (broken && path.startsWith("/api/measures") ? Response.json({ error: "x" }, { status: 503 }) : undefined) });
  const said = await screen.says("The list could not be loaded.");
  broken = false;
  await screen.page.getByRole("button", { name: "Try again" }).click();
  return [said, await soon(count(screen), `${lines.length} measures`)];
}, [true, `${lines.length} measures`]);
await cases.same("S-EXPL-004-4", "the storage does not answer", async () => (await visit({ files: { [LIST]: BROKEN } })).says("The list could not be loaded."), true);

await cases.end();
