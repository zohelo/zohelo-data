/*
Scenario check of EXPL-005: a measure before any value.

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
import { BROKEN, Cases, barriers, mount, once, plain } from "../browser.mjs";
import { lake, soon } from "../explorer.mjs";

const PROVES = ["portal/app/src/explorer/measure/About.tsx", "portal/app/src/explorer/measure/load.ts", "portal/app/src/explorer/list/page.tsx"];

const cases = new Cases();
const first = once(() => mount({ page: "src/explorer/list/page.tsx", visit: "/explorer", files: lake() }));
const NAMES = { registered_unemployment_rate: "Registered unemployment rate", births: "Births", wages: "Wages" };
const part = (screen, id) => screen.page.getByRole("region", { name: NAMES[id], exact: true });
const click = (screen, id) => screen.page.getByRole("button", { name: NAMES[id], exact: true }).click();
const opened = async (id, files = lake()) => {
  const screen = await (await first()).again({ files });
  await click(screen, id);
  await part(screen, id).waitFor();
  return screen;
};
const facts = async (place) => {
  await place.locator("dd").first().waitFor();
  const [names, texts] = [await place.locator("dt").allInnerTexts(), await place.locator("dd").allInnerTexts()];
  return Object.fromEntries(names.map((name, n) => [plain(name), plain(texts[n])]));
};

await cases.same("S-EXPL-005-1", "registered_unemployment_rate => 8 facts, 0 data files", async () => {
  const screen = await opened("registered_unemployment_rate");
  const found = await facts(part(screen, "registered_unemployment_rate"));
  const files = screen.requests.filter((r) => /parquet|explorer\/links/.test(r)).length;
  return [`${Object.keys(found).length} facts, ${files} data files`, found];
}, ["8 facts, 0 data files", { Definition: "Definition of registered_unemployment_rate.", Unit: "percent", Publisher: "GUS", Terms: "Free use with credit.", "How often": "year", "First period": "2003", "Last period": "2025", "Areas and breakdowns": "Poland, 16 voivodeships" }]);
await cases.same("S-EXPL-005-1", "one at a time, and its address opens it again", async () => {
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

await cases.same("S-EXPL-005-2", 'no definition => "The publisher gives no definition here", 1 link to the publisher', async () => {
  const screen = await opened("wages", lake({ wages: { definition_pl: "", definition_en: "" } }));
  const text = (await facts(part(screen, "wages"))).Definition;
  const link = part(screen, "wages").getByRole("link", { name: "Read it at the publisher" });
  return [text.includes("The publisher gives no definition here"), await link.count(), await link.getAttribute("href")];
}, [true, 1, "https://stat.gov.pl"]);

await cases.same("S-EXPL-005-3", 'BDL 60559 => "Not a checked KPI"', async () => {
  const [ordinary, kpi] = [await opened("births"), await opened("registered_unemployment_rate")];
  await facts(part(kpi, "registered_unemployment_rate"));
  await facts(part(ordinary, "births"));
  const text = plain(await part(ordinary, "births").innerText());
  return [text.includes("Not a checked KPI"), text.includes("Urodzenia"), plain(await part(kpi, "registered_unemployment_rate").innerText()).includes("Not a checked KPI")];
}, [true, true, false]);

await cases.same("S-EXPL-005-1", "it cannot be read: the list stays", async () => {
  const screen = await (await first()).again({ files: { ...lake(), "06_published/portal/v1/blocks/wages.json": BROKEN } });
  await click(screen, "wages");
  return [await screen.says("The measure could not be loaded."), await screen.page.getByRole("button", { name: "Births", exact: true }).count()];
}, [true, 1]);
await cases.same("S-EXPL-005-1", "everyone can use it: no barrier that a script finds", async () => barriers(await opened("births"), 360), []);
await cases.end();
