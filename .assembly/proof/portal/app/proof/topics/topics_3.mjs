/*
Scenario check of TOPIC-007: the page of topics. Approved picture: screens/topics.png.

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
import { BROKEN, Cases, plain } from "../browser.mjs";
import { REVIEW, rows, storage, topic, visit } from '../worlds/topics_topics.mjs';

const PROVES = ["portal/app/src/topics/page.tsx", "portal/app/src/topics/load.ts", "portal/app/functions/api/topics.js"];

const cases = new Cases();

await cases.same("S-TOPIC-007-1", "up to 5 headlines with links that open in a new window", async () => {
  const row = (await rows(await visit(storage()))).first();
  const links = row.getByRole("link", { name: /Headline/ });
  const before = await links.count();
  await row.getByRole("button", { name: "4 more" }).click();
  await links.nth(4).waitFor();
  return [before, await links.count(), await links.first().getAttribute("href"), await links.first().getAttribute("target"), (await links.first().getAttribute("rel"))?.includes("noopener")];
}, [1, 5, "https://news.example.com/1", "_blank", true]);
await cases.same("S-TOPIC-007-1", "a headline with another kind of address is no link", async () => {
  const row = (await rows(await visit(storage()))).nth(1);
  return [plain(await row.innerText()).includes("Headline 1"), await row.getByRole("link").count()];
}, [true, 0]);

await cases.same("S-TOPIC-007-2", 'no KPI => "No KPI measures this topic"', async () => {
  const all = await rows(await visit(storage()));
  return [plain(await all.nth(1).innerText()).includes("No KPI measures this topic"), plain(await all.first().innerText()).includes("No KPI measures this topic")];
}, [true, false]);

await cases.same("S-TOPIC-007-3", '0 => "No topic is above its usual level."', async () => {
  const screen = await visit(storage({ week: [topic("quiet", 1, 1), topic("quieter", 2, 0.4)] }));
  return [await screen.says("No topic is above its usual level."), await screen.page.locator("table tbody tr").count()];
}, [true, 0]);
await cases.same("S-TOPIC-007-3", "no copy yet, and a copy that cannot be read", async () => {
  const files = storage();
  delete files[REVIEW];
  return [await (await visit(files)).says("There are no topics yet."), await (await visit({ ...storage(), [REVIEW]: BROKEN })).says("The topics could not be loaded.")];
}, [true, true]);

await cases.end();
