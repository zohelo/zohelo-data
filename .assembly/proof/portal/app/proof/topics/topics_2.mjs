/*
Scenario check of TOPIC-006: the page of topics. Approved picture: screens/topics.png.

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
import { barriers, Cases, plain } from "../browser.mjs";
import { rows, storage, visit } from '../worlds/topics_topics.mjs';

const PROVES = ["portal/app/src/topics/load.ts", "portal/app/src/topics/page.tsx", "portal/app/functions/api/topics.js"];

const cases = new Cases();

await cases.same("S-TOPIC-006-1", "week => 10 topics, first: inflation, 1.8 times its usual level", async () => {
  const screen = await visit(storage());
  const all = await rows(screen);
  const one = plain(await all.first().innerText());
  const names = await screen.page.evaluate(() => [...document.querySelectorAll("table tbody tr")].map((r) => r.cells[0].innerText.trim()));
  const level = await all.first().getByLabel("1.8 times its usual level").or(all.first().getByTitle("1.8 times its usual level")).or(all.first().getByText("1.8 times its usual level")).count();
  const has = (words) => words.every((word) => one.includes(word));
  return [`${await all.count()} topics, first: ${names[0].split("\n")[0]}, ${level ? "1.8 times its usual level" : "?"}`, names.map((n) => n.split("\n")[0]).join(), has(["1.8 ×", "rising"]), has(["news"]) && !one.includes("articles"), has(["Consumer prices", "2.5", "percent", "Core inflation"]) && !one.includes("Nothing yet"), await screen.page.getByRole("button", { name: "Week", exact: true }).getAttribute("aria-pressed")];
}, ["10 topics, first: inflation, 1.8 times its usual level", "inflation,tariffs,housing,wages,energy,budget,trade,zloty,rates,farming", true, true, true, "true"]);
await cases.same("S-TOPIC-006-1", "another period", async () => {
  const screen = await visit(storage());
  await rows(screen);
  await screen.page.getByRole("button", { name: "Year", exact: true }).click();
  await screen.page.waitForFunction(() => document.querySelectorAll("table tbody tr").length === 1);
  return plain(await (await rows(screen)).first().innerText()).startsWith("housing");
}, true);

await cases.same("S-TOPIC-006-1", "everyone can use it: no barrier that a script finds", async () => {
  const screen = await visit(storage());
  await rows(screen);
  return barriers(screen, 360);
}, []);
await cases.end();
