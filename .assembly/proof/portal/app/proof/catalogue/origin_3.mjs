/*
Scenario check of CAT-018: made from and used for, one step at a time.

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
const press = async ({ page }, ...keys) => {
  for (const key of keys) await page.keyboard.press(key);
};
const focus = ({ page }) => page.evaluate(() => document.activeElement.textContent);
const told = ({ page }) => page.locator("[data-told]").innerText();

const cases = new Cases();

await cases.same("S-CAT-018-3", "left, Enter => step before opens", async () => {
  const screen = await visit();
  await press(screen, "Tab", "Tab");
  const start = await focus(screen);
  await press(screen, "ArrowLeft", "Enter");
  return [start, await name(screen) === FACT ? "step before opens" : await name(screen), await focus(screen), await told(screen)];
}, ["unemployment_rate", "step before opens", FACT, FACT]);
await cases.same("S-CAT-018-3", "every step can be opened with the keys, and at the border the focus stays", async () => {
  const screen = await visit();
  await press(screen, "Tab", "Tab", "ArrowLeft", "Enter", "ArrowLeft", "ArrowLeft", "ArrowUp");
  const found = [await focus(screen)];
  await press(screen, "ArrowDown", "ArrowDown", "ArrowDown");
  found.push(await focus(screen));
  await press(screen, "ArrowUp");
  found.push(await focus(screen));
  await press(screen, "ArrowRight");
  found.push(await focus(screen));
  await press(screen, "ArrowRight", "ArrowRight", "ArrowDown", "ArrowDown", "Enter");
  return [...found, await name(screen)];
}, ["gold_stage.block_mrpips", "silver.mrpips", "silver.gus_bdl", FACT, "employment"]);
await cases.same("S-CAT-018-3", "Tab goes through and not into the lists", async () => {
  const screen = await visit();
  await press(screen, "Tab", "Tab", "Tab");
  return screen.page.evaluate(() => document.activeElement.closest("section")?.tagName ?? "outside");
}, "outside");
await cases.end();
