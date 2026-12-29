/*
Scenario check of CAT-014: one search for everything.

Written by the architect before the code. The parts:

  src/catalogue/search/find.ts    the search itself, in memory, without the page:
      Entry     an entry of /api/catalogue (.assembly/agreed/warehouse/catalogue/light_file.py)
      KINDS     ["kpi", "measure", "table", "column", "dimension", "source"], the order of the results
      find(entries, text, { kind, layer }) => Entry[]
                Every word of the text stands in the name, name_en, name_pl or description, also as a part of a word. Large
                and small letters are the same, a letter with a mark is the same as without: ł l, ą a, ż z. Without a
                text every entry is found. kind is one of KINDS. layer is what stands before the first point in the name of
                a table or column ("gold"); no other kind has one. Order: as in KINDS; within a kind first those with
                every word in their names, then the others; else as they stand in the list.
  src/catalogue/search/page.tsx   page = { address: "/search", name: "Search" }. It asks /api/catalogue once.
      address   /search?q=bezrob&kind=table&layer=gold is what is typed and chosen. It changes with every letter, without a
                new step for the button Back; an empty part is left out. The field keeps its text itself, because the router is late and letters
                typed fast would be lost.
      field     type="search", named "Find a measure, table or source"; with a text a button "Clear" beside it.
      number    role="status": "14 results", "1 result", "1,234 results", "0 results. Try a shorter word or fewer filters."
      kinds     role="group" named "Kind", one button per kind: "All 14", "KPIs 2", "Measures 3", "Tables 4", "Columns 4",
                "Dimensions 1", "Sources 1". The numbers follow the text and the layer. The chosen one has
                aria-pressed="true". A kind without results is left out, but not the chosen one.
      layer     a list to choose from, named "Layer": All layers, Gold, Gold stage, Silver, Bronze, Meta.
      results   a list named "Results", 50 at first, a button "Show more" adds 50. Each has the word of its kind (KPI, Measure,
                Table, Column, Dimension, Source), its title, a line about it, and StateMark when it has a state
                ("on hold", "waiting" and "ended" are hold):
                  KPI, measure   name_pl, else name_en, else name      line: name_en, unit
                  table          name with its layer                   line: "One row is " and row, else description
                  column         the last part of the name             line: "In gold.x"
                  dimension      as a KPI                              line: name
                  source         as a KPI                              line: publisher
                The title is a link when `pages` of shell/pages.ts has a page for its address (matchPath of react-router):
                /explorer/m/<name>, /table/<name with layer> (a column: its table), /source/<name>. Else it is only text.
      waiting   Waiting; not loaded: Message with "The list could not be loaded.", the details "HTTP 503" and "Try again".
  src/catalogue/speed.yaml        the address that PORT-016 measures every week and the files of the lakehouse behind it:
                - address: /search?q=bezrob
                  files: [06_published/portal/v1/catalogue.json]
*/
import { Cases, plain } from "../browser.mjs";
import { LIST, field, kind, kinds, number, results, type, visit } from '../worlds/catalogue_search.mjs';

const PROVES = ["portal/app/src/catalogue/search/page.tsx", "portal/app/src/catalogue/search/*", "portal/app/src/catalogue/speed.yaml"];

const cases = new Cases();
await cases.same("S-CAT-014-1", "the address keeps the text, Clear takes it away, the list is asked for once", async () => {
  const screen = await type("bezrob", { visit: "/search" });
  await number(screen, "14 results");
  const kept = new URL(screen.page.url()).search;
  await screen.page.getByRole("button", { name: "Clear" }).click();
  const all = await number(screen, `${LIST.length} results`);
  return [kept, all, new URL(screen.page.url()).search, await field(screen).inputValue(), await screen.page.getByRole("button", { name: "Clear" }).count(), screen.requests.filter((r) => r === "/api/catalogue").length];
}, ["?q=bezrob", `${LIST.length} results`, "", "", 0, 1]);

await cases.same("S-CAT-014-3", 'Gold tables => "51 results"', async () => {
  const screen = await visit();
  const all = await number(screen, "results");
  await kind(screen, /^Tables/).click();
  const tables = await number(screen, "53 results");
  await screen.page.getByLabel("Layer").selectOption({ label: "Gold" });
  const gold = await number(screen, "51 results");
  const shown = (await results(screen).allInnerTexts()).map(plain);
  return [all, tables, `"${gold}"`, shown.every((text) => text.startsWith("Table gold.")), await kinds(screen), new URL(screen.page.url()).searchParams.toString()];
}, [`${LIST.length} results`, "53 results", '"51 results"', true, ["All 56", "Tables 51", "Columns 5"], "kind=table&layer=gold"]);
await cases.same("S-CAT-014-3", "an address with a choice opens with it", async () => {
  const screen = await visit({ visit: "/search?q=bezrob&kind=table&layer=gold" });
  const found = await number(screen, "1 result");
  return [found, await field(screen).inputValue(), await kind(screen, "Tables 1").getAttribute("aria-pressed"), await screen.page.getByLabel("Layer").locator("option:checked").innerText()];
}, ["1 result", "bezrob", "true", "Gold"]);
await cases.same("S-CAT-014-3", "the layers that can be chosen, and a chosen kind without results stays", async () => {
  const screen = await visit({ visit: "/search?kind=source&layer=silver" });
  await number(screen, "0 results");
  return [(await screen.page.getByLabel("Layer").locator("option").allInnerTexts()).map(plain), await kinds(screen)];
}, [["All layers", "Gold", "Gold stage", "Silver", "Bronze", "Meta"], ["All 4", "Tables 1", "Columns 3", "Sources 0"]]);

await cases.end();
