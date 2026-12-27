/*
Scenario check of TOPIC-002: the page of topics. Approved picture: screens/topics.png.

Written by the architect before the code. The parts:

  functions/api/topics.js     GET /api/topics, behind the sign-in: the internal copy 06_published/v1/review/topics.json as it is, with one more list per topic, `kpis`: for each of its kpi_keys, in their order,
                              { kpi_key, name_en, name_pl, value, unit_en, unit_pl, period } with the newest value for Poland (geography "PL", else the first) of 06_published/v2/latest.json and the names and units
                              of 06_published/v2/catalog.json. A KPI without a value or a name is left out. 404 when there is no copy yet, 503 when a file cannot be read. It never reads v2/topics.json.
  src/topics/load.ts          loadTopics(): asks it, and breaks with an Error on another status than 200 or 404.
  src/topics/page.tsx         page = { address: "/topics", name: "Topics" }, in the menu as pages.ts says, inside <Frame> of src/explorer
      h1        "What is talked about, and what the data says"
      periods   <div role="group" aria-label="Period"> with the buttons Day, Week, Month, Quarter, Year; Week first; the chosen one has aria-pressed="true"; below it the days "14 to 20 Dec 2026"
      table     a row for each topic whose heat is above 1, in the order of rank; columns: Topic, Against usual, Where, Newest headlines, What the data says
          Against usual     "1.8 ×" with the description "1.8 times its usual level", and "rising", "falling" or "steady" for the trend up, down or flat
          Where             the signals that are above 1: "news", "articles" (volume), "page views" (attention)
          Newest headlines  the first one as a link that opens in a new window (rel has "noopener"), with outlet and day; the button "4 more" shows the others, at most 5 in all
          What the data says     name, value, unit and period of each KPI; without one "No KPI measures this topic"
      No topic above 1: "No topic is above its usual level."      No copy yet (404): "There are no topics yet."
      Failed: <Message what="The topics could not be loaded." onRetry>.   An address of a headline that is not http or https is shown as text, no link.
*/
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { ask, barriers, BROKEN, Cases, mount, once, plain, ROOT } from "../browser.mjs";

const PROVES = ["portal/app/src/topics/page.tsx", "portal/app/src/topics/load.ts", "portal/app/functions/api/topics.js"];

const headline = (n) => ({ title: `Headline ${n}`, url: `https://news.example.com/${n}`, outlet: "Bankier.pl", lang: "pl", published_at: `2026-12-20T0${9 - n}:00:00Z` });
const topic = (key, rank, heat, more = {}) => ({ topic_key: key, name_pl: `${key} po polsku`, name_en: key, rank, heat, trend: "up", kpi_keys: ["cpi"], headlines: [1, 2, 3, 4, 5].map(headline), next_release: null, signals: { news: heat, volume: 0.9, attention: null }, ...more });
const others = ["housing", "wages", "energy", "budget", "trade", "zloty", "rates", "farming"].map((key, n) => topic(key, n + 3, 1.6 - n / 20, { trend: "flat" }));
const week = [topic("inflation", 1, 1.8, { kpi_keys: ["cpi", "without_value", "core"] }), topic("tariffs", 2, 1.7, { kpi_keys: [], trend: "down", headlines: [{ ...headline(1), url: "javascript:alert(1)" }] }), ...others, topic("quiet", 11, 0.8)];
const review = (topics) => ({ version: 2, generated_at: "2026-12-21T03:00:00Z", periods: Object.fromEntries(["day", "week", "month", "quarter", "year"].map((p) => [p, { window: { from: "2026-12-14", to: "2026-12-20" }, topics: topics[p] ?? [] }])) });
const newest = (kpi_key, geography, value, period) => ({ kpi_key, geography, source_key: "gus", unit_key: "percent", period, value });
const REVIEW = "06_published/v1/review/topics.json";
const storage = (topics = { week: week, day: [topic("quiet", 1, 1)], year: [topic("housing", 1, 1.2)] }) => ({
  [REVIEW]: review(topics),
  "06_published/v2/latest.json": { version: 2, values: [newest("cpi", "EU27", 2.2, "2026-11"), newest("cpi", "PL", 2.5, "2026-11"), newest("core", "PL", 3, "2026-11")] },
  "06_published/v2/catalog.json": { version: 2, units: [{ unit_key: "percent", name_en: "percent", name_pl: "procent" }], kpis: [["cpi", "Consumer prices"], ["core", "Core inflation"], ["without_value", "Nothing yet"]].map(([kpi_key, name_en]) => ({ kpi_key, name_en, name_pl: `${name_en} (PL)`, unit_key: "percent" })) },
});
const cases = new Cases();
const first = once(() => mount({ page: "src/topics/page.tsx", files: storage(), visit: "/topics" }));
const visit = async (files) => (await first()).again({ files, visit: "/topics" });
const rows = async (screen) => {
  await screen.page.locator("table tbody tr").first().waitFor();
  return screen.page.locator("table tbody tr");
};

await cases.same("S-TOPIC-002-1", "week => 10 topics, first: inflation, 1.8 times its usual level", async () => {
  const screen = await visit(storage());
  const all = await rows(screen);
  const one = plain(await all.first().innerText());
  const names = await screen.page.evaluate(() => [...document.querySelectorAll("table tbody tr")].map((r) => r.cells[0].innerText.trim()));
  const level = await all.first().getByLabel("1.8 times its usual level").or(all.first().getByTitle("1.8 times its usual level")).or(all.first().getByText("1.8 times its usual level")).count();
  const has = (words) => words.every((word) => one.includes(word));
  return [`${await all.count()} topics, first: ${names[0].split("\n")[0]}, ${level ? "1.8 times its usual level" : "?"}`, names.map((n) => n.split("\n")[0]).join(), has(["1.8 ×", "rising"]), has(["news"]) && !one.includes("articles"), has(["Consumer prices", "2.5", "percent", "Core inflation"]) && !one.includes("Nothing yet"), await screen.page.getByRole("button", { name: "Week", exact: true }).getAttribute("aria-pressed")];
}, ["10 topics, first: inflation, 1.8 times its usual level", "inflation,tariffs,housing,wages,energy,budget,trade,zloty,rates,farming", true, true, true, "true"]);
await cases.same("S-TOPIC-002-1", "up to 5 headlines with links that open in a new window", async () => {
  const row = (await rows(await visit(storage()))).first();
  const links = row.getByRole("link", { name: /Headline/ });
  const before = await links.count();
  await row.getByRole("button", { name: "4 more" }).click();
  await links.nth(4).waitFor();
  return [before, await links.count(), await links.first().getAttribute("href"), await links.first().getAttribute("target"), (await links.first().getAttribute("rel"))?.includes("noopener")];
}, [1, 5, "https://news.example.com/1", "_blank", true]);
await cases.same("S-TOPIC-002-1", "a headline with another kind of address is no link", async () => {
  const row = (await rows(await visit(storage()))).nth(1);
  return [plain(await row.innerText()).includes("Headline 1"), await row.getByRole("link").count()];
}, [true, 0]);
await cases.same("S-TOPIC-002-1", "another period", async () => {
  const screen = await visit(storage());
  await rows(screen);
  await screen.page.getByRole("button", { name: "Year", exact: true }).click();
  await screen.page.waitForFunction(() => document.querySelectorAll("table tbody tr").length === 1);
  return plain(await (await rows(screen)).first().innerText()).startsWith("housing");
}, true);

await cases.same("S-TOPIC-002-2", 'no KPI => "No KPI measures this topic"', async () => {
  const all = await rows(await visit(storage()));
  return [plain(await all.nth(1).innerText()).includes("No KPI measures this topic"), plain(await all.first().innerText()).includes("No KPI measures this topic")];
}, [true, false]);

await cases.same("S-TOPIC-002-3", '0 => "No topic is above its usual level."', async () => {
  const screen = await visit(storage({ week: [topic("quiet", 1, 1), topic("quieter", 2, 0.4)] }));
  return [await screen.says("No topic is above its usual level."), await screen.page.locator("table tbody tr").count()];
}, [true, 0]);
await cases.same("S-TOPIC-002-3", "no copy yet, and a copy that cannot be read", async () => {
  const files = storage();
  delete files[REVIEW];
  return [await (await visit(files)).says("There are no topics yet."), await (await visit({ ...storage(), [REVIEW]: BROKEN })).says("The topics could not be loaded.")];
}, [true, true]);

await cases.same("S-TOPIC-002-4", "public files => 0", async () => {
  const asked = [];
  const answer = await ask("/api/topics", { files: storage() }, {}, asked);
  const only = { ...storage(), "06_published/v2/topics.json": review({ week }) };
  delete only[REVIEW];
  const without = await ask("/api/topics", { files: only });
  const settings = readFileSync(join(ROOT, "warehouse/warehouse.yaml"), "utf8");
  return [answer.status, (await answer.json()).periods.week.topics[0].kpis?.map((k) => `${k.name_en} ${k.value} ${k.unit_en} ${k.period}`), without.status, `${asked.filter((path) => String(path).includes("v2/topics")).length}`, /^topics:\n  publish: false$/m.test(settings)];
}, [200, ["Consumer prices 2.5 percent 2026-11", "Core inflation 3 percent 2026-11"], 404, "0", true]);
await cases.same("S-TOPIC-002-1", "everyone can use it: no barrier that a script finds", async () => {
  const screen = await visit(storage());
  await rows(screen);
  return barriers(screen, 360);
}, []);
await cases.end();
