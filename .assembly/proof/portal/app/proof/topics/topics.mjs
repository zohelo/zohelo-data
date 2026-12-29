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

A function is a file like portal/app/functions/api/measures.js: export async function onRequestGet({ request, env }).
env.LAKEHOUSE.get("<path>") gives null when there is no such file, else an object with json(), text() and body; it throws
when the storage does not answer. The answer is JSON with "cache-control": "no-store". functions/_middleware.js has
checked the sign-in before, so a function does nothing for it.
*/
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { ask, Cases, ROOT } from "../browser.mjs";
import { REVIEW, review, storage, week } from '../worlds/topics_topics.mjs';

const PROVES = ["portal/app/functions/api/topics.js", "portal/app/src/topics/page.tsx", "portal/app/src/topics/load.ts"];

const cases = new Cases();

await cases.same("S-TOPIC-002-4", "public files => 0", async () => {
  const asked = [];
  const answer = await ask("/api/topics", { files: storage() }, {}, asked);
  const only = { ...storage(), "06_published/v2/topics.json": review({ week }) };
  delete only[REVIEW];
  const without = await ask("/api/topics", { files: only });
  const settings = readFileSync(join(ROOT, "warehouse/warehouse.yaml"), "utf8");
  return [answer.status, (await answer.json()).periods.week.topics[0].kpis?.map((k) => `${k.name_en} ${k.value} ${k.unit_en} ${k.period}`), without.status, `${asked.filter((path) => String(path).includes("v2/topics")).length}`, /^topics:\n  publish: false$/m.test(settings)];
}, [200, ["Consumer prices 2.5 percent 2026-11", "Core inflation 3 percent 2026-11"], 404, "0", true]);
await cases.end();
