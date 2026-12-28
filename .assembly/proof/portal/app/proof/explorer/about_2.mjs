/*
Scenario check of EXPL-027: a measure before any value.

Written by the architect before the code. The parts:

  src/explorer/measure/load.ts    loadBlock() of .assembly/agreed/portal/app/src/explorer/measure/load.ts, from GET /api/measures?block=<block>
  src/explorer/measure/About.tsx  export default function About({ line, block, language }): the props are the Line and the Block, language "en"
      (when left out) or "pl". <dl> with eight entries, <dt> and <dd>:
          Definition, Unit, Publisher (a link to block.link), Terms, How often (year, quarter, month, week, day), First period, Last period,
          Areas and breakdowns ("Poland, 16 voivodeships; Sex": the levels with their number, a level with one area by its name; then the
          breakdowns)
      Without a definition: "The publisher gives no definition here" with a link "Read it at the publisher" to block.link.
      Not a KPI: "Not a checked KPI. The publisher calls it: <name_pl>".
  src/explorer/list/page.tsx      A click on the name of a measure opens it below its line, in <section aria-label="<name>">; a second
      click closes it. Only one is open. The address gets open=<id>, so it can be sent. The name is a button with aria-expanded; the link "Open"
      stays. No other request than /api/measures.
      Not readable: <Message what="The measure could not be loaded." onRetry> in this place; the list stays.
*/
import { Cases, barriers } from "../browser.mjs";
import { lake, soon } from "../explorer.mjs";
import { click, facts, first, opened, part } from '../worlds/explorer_about.mjs';

const PROVES = ["portal/app/src/explorer/measure/About.tsx", "portal/app/src/explorer/list/page.tsx", "portal/app/src/explorer/measure/load.ts"];

const cases = new Cases();

await cases.same("S-EXPL-027-1", "registered_unemployment_rate => 8 facts, 0 data files", async () => {
  const screen = await opened("registered_unemployment_rate");
  const found = await facts(part(screen, "registered_unemployment_rate"));
  const files = screen.requests.filter((r) => /parquet|explorer\/links/.test(r)).length;
  return [`${Object.keys(found).length} facts, ${files} data files`, found];
}, ["8 facts, 0 data files", { Definition: "Definition of registered_unemployment_rate.", Unit: "percent", Publisher: "GUS", Terms: "Free use with credit.", "How often": "year", "First period": "2003", "Last period": "2025", "Areas and breakdowns": "Poland, 16 voivodeships" }]);
await cases.same("S-EXPL-027-1", "one at a time, and its address opens it again", async () => {
  const screen = await opened("births");
  const sex = (await facts(part(screen, "births")))["Areas and breakdowns"];
  await click(screen, "wages");
  await part(screen, "wages").waitFor();
  const address = new URL(screen.page.url());
  const there = await (await first()).again({ visit: address.pathname + address.search });
  await part(there, "wages").waitFor();
  const link = await there.page.getByRole("link", { name: "Open Wages", exact: true }).getAttribute("href");
  await click(there, "wages");
  return [sex, await part(screen, "births").count(), link, await soon(() => part(there, "wages").count(), 0)];
}, ["Poland, 16 voivodeships; Sex", 0, "/explorer/m/wages", 0]);

await cases.same("S-EXPL-027-2", 'no definition => "The publisher gives no definition here", 1 link to the publisher', async () => {
  const screen = await opened("wages", lake({ wages: { definition_pl: "", definition_en: "" } }));
  const text = (await facts(part(screen, "wages"))).Definition;
  const link = part(screen, "wages").getByRole("link", { name: "Read it at the publisher" });
  return [text.includes("The publisher gives no definition here"), await link.count(), await link.getAttribute("href")];
}, [true, 1, "https://stat.gov.pl"]);

await cases.same("S-EXPL-027-1", "everyone can use it: no barrier that a script finds", async () => barriers(await opened("births"), 360), []);
await cases.end();
