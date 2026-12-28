/*
Scenario check of CAT-017: made from and used for, one step at a time.

Written by the architect before the code. The parts:

  src/catalogue/origin/steps.ts      without the page:
      load()    asks /api/catalogue (.assembly/agreed/portal/app/functions/api/catalogue.js) and answers its "steps": pairs
                [from, to] with names such as source:nbp, bronze.x, silver.x, gold.x, kpi:unemployment_rate,
                file:v1/kpi/unemployment_rate/latest.json. Another status than 200 throws "HTTP 503".
      neighbours(name, steps) => { before, after }     the names one step away, every one once, by the alphabet
      count(names)    "1 table", "2 tables, 7 KPIs", "1 source", "1 file", "nothing"; in the order sources, tables, KPIs, files.
                      What does not begin with source:, kpi: or file: is a table.
  src/catalogue/origin/Origin.tsx    the names of .assembly/agreed/portal/app/src/catalogue/origin/Origin.tsx. It asks once.
      <section aria-label="Made from and used for"> with three columns, below each other when the window is narrow:
        left      a heading "1 table before", a list named "Made from" with one button per name
        middle    the name itself, with aria-current="true"
        right     a heading "1 file after", a list named "Used for" with one button per name
      Names are shown without source:, kpi: or file:.
      A click, or Enter, on a button puts that name in the middle with its own neighbours, tells onOpen its whole name and
      moves the focus to the middle. When `name` changes, it stands in the middle again.
      Keys      Tab reaches only the middle one. Left and right go to the first name of the next column, up and down inside a
                column; at the border the focus stays.
      Waiting while it loads; not loaded: Message with "Made from and used for could not be read.", the details, "Try again".
*/
import { Cases, mount, once, plain } from "../browser.mjs";

const PROVES = ["portal/app/src/catalogue/origin/Origin.tsx", "portal/app/src/catalogue/origin/steps.ts", "portal/app/src/catalogue/origin/*"];

const FACT = "gold.fact_labour_market_monthly";
const KPIS = ["employment", "job_offers", "unemployment_rate", "vacancies", "wages", "wages_real", "youth_rate"];
const FILE = "file:v1/kpi/unemployment_rate/latest.json";
const STEPS = [
  ...KPIS.toReversed().map((kpi) => [FACT, `kpi:${kpi}`]),
  [FACT, "gold.fact_labour_market_yearly"],
  [FACT, "gold.labour_view"],
  ["silver.mrpips", FACT],
  ["silver.gus_bdl", FACT],
  ["silver.gus_bdl", FACT],
  ["gold_stage.block_mrpips", FACT],
  ["bronze.mrpips", "silver.mrpips"],
  ["source:mrpips", "bronze.mrpips"],
  ["kpi:unemployment_rate", FILE],
];
const answers = (path) => (path === "/api/catalogue" ? Response.json({ made: "2026-12-27T03:42:00Z", entries: [], steps: STEPS }) : undefined);
const entry = `
  import { useState } from "react";
  import { createRoot } from "react-dom/client";
  import Origin from "@/catalogue/origin/Origin";
  function Test() {
    const [name, setName] = useState("kpi:unemployment_rate");
    const [told, setTold] = useState([]);
    return <main><button onClick={() => setName("bronze.mrpips")}>another page</button><Origin name={name} onOpen={(n) => setTold((all) => [...all, n])} /><p data-told>{told.join(" ")}</p></main>;
  }
  createRoot(document.getElementById("root")).render(<Test />);`;
const first = once(() => mount({ entry, answers }));
const visit = async (more = {}) => {
  const screen = await (await first()).again(more);
  await middle(screen).waitFor();
  return screen;
};
const middle = ({ page }) => page.locator("[aria-current=true]");
const name = async (screen) => plain(await middle(screen).innerText());
const names = async ({ page }, list) => (await page.getByRole("list", { name: list, exact: true }).getByRole("button").allInnerTexts()).map(plain);
const headings = async ({ page }) => (await page.getByRole("region", { name: "Made from and used for" }).getByRole("heading").allInnerTexts()).map(plain);
const focus = ({ page }) => page.evaluate(() => document.activeElement.textContent);
const open = (screen, words) => screen.page.getByRole("button", { name: words, exact: true }).click();
const told = ({ page }) => page.locator("[data-told]").innerText();

const cases = new Cases();

await cases.same("S-CAT-017-2", "fact_labour_market_monthly => before: 3, after: 9", async () => {
  const screen = await visit();
  await open(screen, FACT);
  return `${await name(screen)}: before: ${(await names(screen, "Made from")).length}, after: ${(await names(screen, "Used for")).length}`;
}, `${FACT}: before: 3, after: 9`);
await cases.same("S-CAT-017-2", "its neighbours by the alphabet and by kind; the page is told", async () => {
  const screen = await visit();
  await open(screen, FACT);
  return [await names(screen, "Made from"), (await names(screen, "Used for")).slice(0, 4), await headings(screen), await told(screen), await focus(screen)];
}, [["gold_stage.block_mrpips", "silver.gus_bdl", "silver.mrpips"], ["gold.fact_labour_market_yearly", "gold.labour_view", "employment", "job_offers"], ["3 tables before", "2 tables, 7 KPIs after"], FACT, FACT]);
await cases.same("S-CAT-017-2", "on to the source, where nothing is before", async () => {
  const screen = await visit();
  for (const step of [FACT, "silver.mrpips", "bronze.mrpips"]) await open(screen, step);
  const bronze = await headings(screen);
  await open(screen, "mrpips");
  return [bronze, await name(screen), await headings(screen), (await told(screen)).split(" ").pop()];
}, [["1 source before", "1 table after"], "mrpips", ["nothing before", "1 table after"], "source:mrpips"]);
await cases.same("S-CAT-017-2", "another page puts its own name in the middle", async () => {
  const screen = await visit();
  await open(screen, FACT);
  await open(screen, "another page");
  await middle(screen).filter({ hasText: "bronze.mrpips" }).waitFor().catch(() => undefined);
  return [await name(screen), await told(screen)];
}, ["bronze.mrpips", FACT]);

await cases.end();
