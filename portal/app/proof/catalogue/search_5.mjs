/*
Scenario check of CAT-016: one search for everything.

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
import { readFileSync } from "node:fs";
import { gzipSync } from "node:zlib";
import { join } from "node:path";
import { APP, Cases, plain } from "../browser.mjs";
import { column, field, many, number, visit } from '../worlds/catalogue_search.mjs';

const PROVES = ["portal/app/src/catalogue/search/page.tsx", "portal/app/src/catalogue/speed.yaml", "portal/app/src/catalogue/search/*"];

const cases = new Cases();

await cases.same("S-CAT-016-6", "100 searches => 95th: 2 s or less", async () => {
  const words = many(100, (i) => `word${i}x`);
  const full = many(15000, (i) => column(`gold.big${i % 60}.c${i}`, { description: `${words[i % 100]} ${"meaning of the column ".repeat(4)}${i * 7919}` }));
  const packed = gzipSync(JSON.stringify({ made: "2026-12-27T03:42:00Z", entries: full, steps: [] }));
  const list = (path) => (path === "/api/catalogue" ? new Response(packed, { headers: { "content-type": "text/plain", "content-encoding": "gzip" } }) : undefined);
  const screen = await visit({ answers: list });
  await number(screen, "15,000 results");
  const line = await screen.context.newCDPSession(screen.page);
  await line.send("Network.enable");
  await line.send("Network.emulateNetworkConditions", { offline: false, latency: 20, downloadThroughput: 50e6 / 8, uploadThroughput: 50e6 / 8 });
  const times = [];
  for (const [i, word] of words.entries()) {
    const start = performance.now();
    // Every fifth opens the page with the word, the others are asked on the open page.
    if (i % 5 === 0) await screen.page.goto(`${screen.address}/search?q=${word}`);
    else await field(screen).fill(word);
    await screen.page.getByRole("list", { name: "Results" }).getByText(`c${i || 100}`, { exact: true }).waitFor();
    if (plain(await screen.page.getByRole("status").innerText()) !== "150 results") return `${word}: ${await screen.text()}`.slice(0, 300);
    times.push(performance.now() - start);
  }
  const slow = times.sort((a, b) => a - b)[94];
  return `95th: ${slow <= 2000 ? "2 s or less" : `${(slow / 1000).toFixed(1)} s`}`;
}, "95th: 2 s or less");
await cases.same("S-CAT-016-6", "its address is in speed.yaml, with the file behind it", () => {
  const lines = readFileSync(join(APP, "src/catalogue/speed.yaml"), "utf8").split("\n").map((l) => l.replace(/\s+#.*|^#.*/, "").trimEnd()).filter(Boolean);
  const at = lines.findIndex((l) => /^- address: ["']?\/search\?q=bezrob["']?$/.test(l));
  return [at >= 0, /^ {2}files: \[["']?06_published\/portal\/v1\/catalogue\.json["']?\]$/.test(lines[at + 1] ?? "")];
}, [true, true]);
await cases.end();
