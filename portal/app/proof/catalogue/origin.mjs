/*
Scenario check of CAT-007: made from and used for, one step at a time.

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
import { Cases, cutOff, mount, once, plain } from "../browser.mjs";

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
const open = (screen, words) => screen.page.getByRole("button", { name: words, exact: true }).click();

const cases = new Cases();
await cases.same("S-CAT-007-1", "unemployment_rate => 1 table before, 1 file after", async () => (await headings(await visit())).join(", "), "1 table before, 1 file after");
await cases.same("S-CAT-007-1", "only the first step, not the whole chain", async () => {
  const screen = await visit();
  return [await name(screen), await names(screen, "Made from"), await names(screen, "Used for")];
}, ["unemployment_rate", [FACT], ["v1/kpi/unemployment_rate/latest.json"]]);
await cases.same("S-CAT-007-1", "the list is asked for once, and it fits a phone", async () => {
  const screen = await visit({ width: 360, height: 740 });
  await open(screen, FACT);
  return [screen.requests.filter((r) => r.startsWith("/api")), await cutOff(screen.page)];
}, [["/api/catalogue"], []]);
await cases.same("S-CAT-007-1", "it cannot be read: it says so and can be asked again", async () => {
  let broken = true;
  const screen = await (await first()).again({ answers: (path) => (path.startsWith("/api") && broken ? new Response("no", { status: 503 }) : answers(path)) });
  const alert = screen.page.getByRole("region", { name: "Made from and used for" }).getByRole("alert");
  await alert.waitFor();
  const text = plain(await alert.textContent());
  broken = false;
  await open(screen, "Try again");
  await middle(screen).waitFor();
  return [text.includes("Made from and used for could not be read."), text.includes("HTTP 503"), await alert.count(), await name(screen)];
}, [true, true, 0, "unemployment_rate"]);

await cases.end();
