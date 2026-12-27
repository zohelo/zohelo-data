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
import { readFileSync } from "node:fs";
import { gzipSync } from "node:zlib";
import { join } from "node:path";
import { APP, Cases, cutOff, mount, once, plain } from "../browser.mjs";

const PROVES = ["portal/app/src/catalogue/search/*", "portal/app/src/catalogue/speed.yaml"];

const RATE = { kind: "kpi", name: "unemployment_rate", name_en: "Registered unemployment rate", name_pl: "Stopa bezrobocia rejestrowanego", unit: "%", state: "good" };
const many = (count, make) => Array.from({ length: count }, (_, i) => make(i + 1));
const table = (name, more = {}) => ({ kind: "table", name, name_en: name, name_pl: name, state: "good", ...more });
const column = (name, more = {}) => ({ kind: "column", name, table: name.split(".").slice(0, 2).join("."), name_en: name.split(".").pop(), name_pl: name.split(".").pop(), ...more });

// 14 entries about unemployment, the KPIs not first; 51 tables of Gold.
const LIST = [
  { kind: "source", name: "mrpips", name_en: "Unemployment (MRPiPS)", name_pl: "Bezrobocie (MRPiPS)", publisher: "Ministry of Family", state: "late" },
  column("bronze.mrpips.stopa_bezrobocia", { state: "late" }),
  ...many(3, (i) => column(`silver.mrpips.bezrobotni_${i}`)),
  { kind: "dimension", name: "labour_status", name_en: "Labour status", name_pl: "Status na rynku pracy", description: "Pracujący, bezrobotny, bierny" },
  table("gold.fact_labour_market_monthly", { description: "Praca i bezrobocie", row: "one measure, area and month" }),
  table("silver.mrpips", { description: "Bezrobocie w powiatach", state: "on hold" }),
  table("gold_stage.bezrobocie"),
  ...many(3, (i) => ({ kind: "measure", name: `gus:B${i}:pct`, name_en: `Unemployed ${i}`, name_pl: `Bezrobotni ${i}`, unit: "persons" })),
  { kind: "kpi", name: "wages", name_en: "Wages", name_pl: "Płaca", description: "Bez osób bezrobotnych" },
  RATE,
  { kind: "kpi", name: "debt", name_en: "Public debt", name_pl: "Zadłużenie sektora publicznego", unit: "mln zł" },
  { kind: "measure", name: "nbp:ref", name_en: "Reference rate" },
  ...many(50, (i) => table(`gold.t${i}`)),
  ...many(5, (i) => column(`gold.t1.c${i}`)),
];

const pagesOf = (...addresses) => `export const mainPlaces = []; export const pages = ${JSON.stringify(addresses.map((address) => ({ address, name: address, folder: "x" })))};`;
const answers = (list) => (path) => path === "/api/catalogue" ? Response.json({ made: "2026-12-27T03:42:00Z", entries: list, steps: [] }) : undefined;
const first = once(() => mount({ page: "src/catalogue/search/page.tsx", visit: "/search", answers: answers(LIST), standIns: { "shell/pages.ts": pagesOf("/table/:name", "/source/:name", "/explorer/m/:measure") } }));
const visit = async (more = {}) => (await first()).again(more);
const field = ({ page }) => page.getByRole("searchbox", { name: "Find a measure, table or source" });
const number = async (screen, words) => {
  await screen.page.getByRole("status").filter({ hasText: words }).waitFor().catch(() => undefined);
  return plain(await screen.page.getByRole("status").last().innerText());
};
const results = ({ page }) => page.getByRole("list", { name: "Results" }).getByRole("listitem");
const kind = ({ page }, name) => page.getByRole("group", { name: "Kind" }).getByRole("button", { name });
const kinds = async ({ page }) => (await page.getByRole("group", { name: "Kind" }).getByRole("button").allInnerTexts()).map(plain);
const type = async (text, more) => {
  const screen = await visit(more);
  await field(screen).pressSequentially(text);
  return screen;
};
const search = once(() => type("bezrob"));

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
await cases.same("S-CAT-006-1", "a number for every kind", async () => {
  const screen = await search();
  return [await kinds(screen), await kind(screen, "All 14").getAttribute("aria-pressed")];
}, [["All 14", "KPIs 2", "Measures 3", "Tables 3", "Columns 4", "Dimensions 1", "Sources 1"], "true"]);
await cases.same("S-CAT-006-1", "what an entry says and where it leads", async () => {
  const found = [];
  for (const at of [0, 2, 5, 6, 7, 8, 12, 13]) {
    const one = results(await search()).nth(at);
    const link = one.getByRole("link");
    found.push([plain(await one.innerText()), (await link.count()) ? decodeURIComponent(await link.getAttribute("href")) : ""]);
  }
  return found;
}, [
  ["KPI Stopa bezrobocia rejestrowanego Registered unemployment rate, % Good", "/explorer/m/unemployment_rate"],
  ["Measure Bezrobotni 1 Unemployed 1, persons", "/explorer/m/gus:B1:pct"],
  ["Table gold_stage.bezrobocie Good", "/table/gold_stage.bezrobocie"],
  ["Table gold.fact_labour_market_monthly One row is one measure, area and month Good", "/table/gold.fact_labour_market_monthly"],
  ["Table silver.mrpips Bezrobocie w powiatach On hold", "/table/silver.mrpips"],
  ["Column stopa_bezrobocia In bronze.mrpips Late", "/table/bronze.mrpips"],
  ["Dimension Status na rynku pracy labour_status", ""],
  ["Source Bezrobocie (MRPiPS) Ministry of Family Late", "/source/mrpips"],
]);
await cases.same("S-CAT-006-1", "without a page for it a result is only text", async () => {
  const screen = await mount({ page: "src/catalogue/search/page.tsx", visit: "/search?q=bezrob", answers: answers(LIST) });
  return [await number(screen, "14 results"), await screen.page.getByRole("link").count()];
}, ["14 results", 0]);
await cases.same("S-CAT-006-1", "the address keeps the text, Clear takes it away, the list is asked for once", async () => {
  const screen = await type("bezrob", { visit: "/search" });
  await number(screen, "14 results");
  const kept = new URL(screen.page.url()).search;
  await screen.page.getByRole("button", { name: "Clear" }).click();
  const all = await number(screen, `${LIST.length} results`);
  return [kept, all, new URL(screen.page.url()).search, await field(screen).inputValue(), await screen.page.getByRole("button", { name: "Clear" }).count(), screen.requests.filter((r) => r === "/api/catalogue").length];
}, ["?q=bezrob", `${LIST.length} results`, "", "", 0, 1]);
await cases.same("S-CAT-006-1", "at most 50 at first, then 50 more; 360 x 740 without scrolling sideways", async () => {
  const screen = await visit({ width: 360, height: 740 });
  await number(screen, `${LIST.length} results`);
  const before = await results(screen).count();
  await screen.page.getByRole("button", { name: "Show more" }).click();
  await results(screen).nth(50).waitFor();
  return [before, await results(screen).count(), await screen.page.getByRole("button", { name: "Show more" }).count(), await cutOff(screen.page)];
}, [50, LIST.length, 0, []]);

const names = async (text, more) => {
  const screen = await type(text, more);
  await number(screen, /result/);
  return (await results(screen).getByRole("link").allInnerTexts()).map(plain);
};
await cases.same("S-CAT-006-2", 'zadluzenie => finds "zadłużenie"', async () => `finds "${(await names("zadluzenie")).join().toLowerCase().split(" ")[0]}"`, 'finds "zadłużenie"');
await cases.same("S-CAT-006-2", "stopa, ZADŁUŻENIE, two words, English", async () => [(await names("stopa")).length, await names("ZADŁUŻENIE"), await names("rejestr stopa"), await names("public DEBT")], [2, ["Zadłużenie sektora publicznego"], ["Stopa bezrobocia rejestrowanego"], ["Zadłużenie sektora publicznego"]]);
await cases.same("S-CAT-006-2", "a KPI that has only one name, and 1 result", async () => {
  const screen = await type("reference");
  return [await number(screen, "1 result"), plain(await results(screen).innerText())];
}, ["1 result", "Measure Reference rate Reference rate"]);

await cases.same("S-CAT-006-3", 'Gold tables => "51 results"', async () => {
  const screen = await visit();
  const all = await number(screen, "results");
  await kind(screen, /^Tables/).click();
  const tables = await number(screen, "53 results");
  await screen.page.getByLabel("Layer").selectOption({ label: "Gold" });
  const gold = await number(screen, "51 results");
  const shown = (await results(screen).allInnerTexts()).map(plain);
  return [all, tables, `"${gold}"`, shown.every((text) => text.startsWith("Table gold.")), await kinds(screen), new URL(screen.page.url()).searchParams.toString()];
}, [`${LIST.length} results`, "53 results", '"51 results"', true, ["All 56", "Tables 51", "Columns 5"], "kind=table&layer=gold"]);
await cases.same("S-CAT-006-3", "an address with a choice opens with it", async () => {
  const screen = await visit({ visit: "/search?q=bezrob&kind=table&layer=gold" });
  const found = await number(screen, "1 result");
  return [found, await field(screen).inputValue(), await kind(screen, "Tables 1").getAttribute("aria-pressed"), await screen.page.getByLabel("Layer").locator("option:checked").innerText()];
}, ["1 result", "bezrob", "true", "Gold"]);
await cases.same("S-CAT-006-3", "the layers that can be chosen, and a chosen kind without results stays", async () => {
  const screen = await visit({ visit: "/search?kind=source&layer=silver" });
  await number(screen, "0 results");
  return [(await screen.page.getByLabel("Layer").locator("option").allInnerTexts()).map(plain), await kinds(screen)];
}, [["All layers", "Gold", "Gold stage", "Silver", "Bronze", "Meta"], ["All 4", "Tables 1", "Columns 3", "Sources 0"]]);

await cases.same("S-CAT-006-4", 'qqqq => "0 results. Try a shorter word or fewer filters."', async () => {
  const screen = await type("qqqq");
  return [`"${await number(screen, "0 results")}"`, await results(screen).count()];
}, ['"0 results. Try a shorter word or fewer filters."', 0]);

await cases.same("S-CAT-006-5", '503 => "The list could not be loaded." and "Try again"', async () => {
  let broken = true;
  const screen = await visit({ visit: "/search?q=bezrob", answers: (path) => (path === "/api/catalogue" && broken ? new Response("no", { status: 503 }) : answers(LIST)(path)) });
  const alert = screen.page.getByRole("alert");
  await alert.waitFor();
  const text = plain(await alert.innerText());
  const said = ["The list could not be loaded.", "Try again"].filter((w) => text.includes(w)).map((w) => `"${w}"`).join(" and ");
  const details = plain(await alert.textContent()).includes("HTTP 503");
  broken = false;
  await screen.page.getByRole("button", { name: "Try again" }).click();
  return [said, details, await number(screen, "14 results"), await alert.count()];
}, ['"The list could not be loaded." and "Try again"', true, "14 results", 0]);

await cases.same("S-CAT-006-6", "100 searches => 95th: 2 s or less", async () => {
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
await cases.same("S-CAT-006-6", "its address is in speed.yaml, with the file behind it", () => {
  const lines = readFileSync(join(APP, "src/catalogue/speed.yaml"), "utf8").split("\n").map((l) => l.replace(/\s+#.*|^#.*/, "").trimEnd()).filter(Boolean);
  const at = lines.findIndex((l) => /^- address: ["']?\/search\?q=bezrob["']?$/.test(l));
  return [at >= 0, /^ {2}files: \[["']?06_published\/portal\/v1\/catalogue\.json["']?\]$/.test(lines[at + 1] ?? "")];
}, [true, true]);
await cases.end();
