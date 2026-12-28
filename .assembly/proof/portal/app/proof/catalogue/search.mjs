/*
Scenario check of CAT-006: one search for everything.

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
import { names, number, results, search, type } from '../worlds/catalogue_search.mjs';

const PROVES = ["portal/app/src/catalogue/search/find.ts", "portal/app/src/catalogue/search/page.tsx", "portal/app/src/catalogue/search/*", "portal/app/src/catalogue/speed.yaml"];

const cases = new Cases();
await cases.same("S-CAT-006-1", 'bezrob => "14 results", first: Stopa bezrobocia rejestrowanego', async () => {
  const screen = await search();
  const found = await number(screen, "14 results");
  return `"${found}", first: ${plain(await results(screen).first().getByRole("link").innerText())}`;
}, '"14 results", first: Stopa bezrobocia rejestrowanego');
await cases.same("S-CAT-006-1", "KPIs first, then measures, tables, columns, dimensions, sources; a word in the name before one in the text", async () => {
  const all = (await results(await search()).allInnerTexts()).map(plain);
  return [all.map((text) => text.split(" ")[0]).join(" "), all[1].includes("Płaca"), all[5].includes("gold_stage.bezrobocie"), all[6].includes("gold.fact_labour_market_monthly")];
}, ["KPI KPI Measure Measure Measure Table Table Table Column Column Column Column Dimension Source", true, true, true]);
await cases.same("S-CAT-006-2", 'zadluzenie => finds "zadłużenie"', async () => `finds "${(await names("zadluzenie")).join().toLowerCase().split(" ")[0]}"`, 'finds "zadłużenie"');
await cases.same("S-CAT-006-2", "stopa, ZADŁUŻENIE, two words, English", async () => [(await names("stopa")).length, await names("ZADŁUŻENIE"), await names("rejestr stopa"), await names("public DEBT")], [2, ["Zadłużenie sektora publicznego"], ["Stopa bezrobocia rejestrowanego"], ["Zadłużenie sektora publicznego"]]);
await cases.same("S-CAT-006-2", "a KPI that has only one name, and 1 result", async () => {
  const screen = await type("reference");
  return [await number(screen, "1 result"), plain(await results(screen).innerText())];
}, ["1 result", "Measure Reference rate Reference rate"]);

await cases.end();
