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
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { APP, barriers, BROKEN, Cases, mount, once, plain, silence } from "../browser.mjs";
import { line, LINES, soon } from "../explorer.mjs";

const PROVES = ["portal/app/src/explorer/list/page.tsx", "portal/app/src/explorer/list/filters.ts", "portal/app/src/explorer/Frame.tsx", "portal/app/src/explorer/speed.yaml"];

const LIST = "06_published/portal/v1/measures.json";
const labour = Array.from({ length: 37 }, (_, n) => line(`work:${n}`, { name_en: `Work ${String(n).padStart(2, "0")}`, subject: "labour", areas: ["country", "voivodeship", "county"] }));
const other = Array.from({ length: 30 }, (_, n) => line(`other:${n}`, { name_en: `Other ${n}`, subject: n % 2 ? "labour" : "prices", areas: n % 2 ? ["country"] : ["country", "county"], publisher: "Eurostat", frequency: "M", firstYear: 2015, lastYear: 2020 }));
const lines = [...LINES, ...labour, ...other];
const cases = new Cases();
const first = once(() => mount({ page: "src/explorer/list/page.tsx", visit: "/explorer", files: { [LIST]: { made: "2026-12-27T03:42:00Z", measures: lines } } }));
const visit = async (how) => (await first()).again(how);
const choose = (screen, name, option) => screen.page.getByLabel(name, { exact: true }).selectOption({ label: option });
const items = (screen) => screen.page.getByRole("list", { name: "Measures" }).getByRole("listitem");
const shown = async (screen) => (await items(screen).allInnerTexts()).map(plain);
const count = (screen) => async () => plain(await screen.page.getByRole("status").innerText());

await cases.same("S-EXPL-004-1", 'labour, county => "37 measures"', async () => {
  const screen = await visit();
  await choose(screen, "Subject", "labour");
  await choose(screen, "Area level", "county");
  const number = await soon(count(screen), "37 measures");
  const all = await shown(screen);
  return [number, all.length, all.every((t) => t.includes("Work"))];
}, ["37 measures", 37, true]);
await cases.same("S-EXPL-004-1", "KPIs first, then by name, with what a line says", async () => {
  const screen = await visit();
  await items(screen).first().waitFor();
  const all = await shown(screen);
  const link = await items(screen).first().getByRole("link", { name: "Open Population", exact: true }).getAttribute("href");
  return [all.slice(0, 2).map((t) => t.includes("KPI")), all[0].includes("Population"), all[2].includes("KPI"), ["Births by age", "persons", "GUS", "year", "2003 to 2025"].filter((w) => !all[2].includes(w)), link];
}, [[true, true], true, false, [], "/explorer/m/population"]);
await cases.same("S-EXPL-004-1", "search, publisher, how often and years; the address opens the same list", async () => {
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
await cases.same("S-EXPL-004-1", "Polish signs are not needed, a long list grows on demand", async () => {
  const screen = await visit({ files: { [LIST]: { measures: [line("x", { name_en: "Płaca" }), ...Array.from({ length: 150 }, (_, n) => line(`m${n}`))] } } });
  await items(screen).first().waitFor();
  const before = await items(screen).count();
  await screen.page.getByRole("button", { name: "Show more" }).click();
  const after = await soon(() => items(screen).count(), 151);
  await screen.page.getByRole("searchbox", { name: "Search" }).fill("placa");
  return [before, after, await soon(count(screen), "1 measure")];
}, [100, 151, "1 measure"]);

await cases.same("S-EXPL-004-2", '0 => "No measure for these filters." and "Remove: county"', async () => {
  const screen = await visit();
  await choose(screen, "Subject", "economy");
  await choose(screen, "Area level", "county");
  const said = await screen.says("No measure for these filters.");
  await screen.page.getByRole("button", { name: "Remove: county" }).click();
  return [said, await soon(count(screen), "1 measure"), await screen.page.getByLabel("Subject", { exact: true }).evaluate((s) => s.selectedOptions[0].label)];
}, [true, "1 measure", "economy"]);

await cases.same("S-EXPL-004-3", "100 openings => 95th: 2 s or less", async () => {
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
await cases.same("S-EXPL-004-3", "it is measured every week", () => {
  const file = join(APP, "src/explorer/speed.yaml");
  const text = existsSync(file) ? readFileSync(file, "utf8") : "";
  return [/address: *["']?\/explorer["']?\s/.test(text), text.includes(LIST)];
}, [true, true]);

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

await cases.same("S-EXPL-004-1", "everyone can use it: no barrier that a script finds", async () => barriers(await visit(), 360), []);
await cases.same("S-EXPL-004-1", "the same while no answer has come", async () => barriers(await visit({ answers: silence })), []);
await cases.end();
