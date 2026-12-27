/*
Scenario check of PORT-018: the page of a table.

Written by the architect before the code. The parts:

  functions/api/table.js     onRequestGet({ request, env }), address /api/table?name=gold.fact_prices_monthly: the entry of the table
                             and its columns, in their order, from 06_published/portal/v1/catalogue.json in env.LAKEHOUSE
                             (.assembly/agreed/warehouse/catalogue/light_file.py). A name without layer means gold. No such table: 404.
                             The file cannot be read: 503.
  src/tablepage/page.tsx     page = { address: "/table/:name", name: "Table" }, not in the menu.
      h1                     name_en; below it the full name gold.fact_prices_monthly and "One row is <row>."
      parts                  <section aria-label="...">, in this order:
        Failed checks        first of all, left out when none failed. Per check: <name>: <text>, since <day>
                             fact_grain: 3 values twice, since 26 Dec
        Columns              Columns.tsx
        Made from, used for  <Origin name="gold.fact_prices_monthly" /> of .assembly/agreed/portal/app/src/catalogue/origin/. A step
                             that is opened leads to /table/<table>, for a source to /source/<source>. When Origin breaks, this part
                             says "Could not be read" and the others stay (React: an error boundary).
        Source               the names of its sources as links to /source/<name>, the publisher and the terms
        Freshness            Publisher's data from 19 Dec, Last checked 21 Dec, Last change 21 Dec
        Checks               14 of 15 passed
                             A table with 0 rows says "No rows yet" below its name.
                             Not there: There is no table gold.x.   Not readable: <Message what="The table could not be read." ...>
  src/tablepage/Columns.tsx  a table with caption, columns Column, Type, What it means, Empty. Empty in percent with at most one
                             decimal: 0 %, 2.1 %, and "under 0.1 %" for a share above 0 that would be shown as 0. A column
                             without the number has an empty cell. Numbers stand to the right.
*/
import { barriers, BROKEN, Cases, mount, once, plain, silence } from "../browser.mjs";

const PROVES = ["portal/app/src/tablepage/*", "portal/app/functions/api/table.js"];

const CATALOGUE = "06_published/portal/v1/catalogue.json";
const names = ["geography_key", "date_key", "measure_key", "value", "value_common_unit", "status_key", "source_key", "loaded_at", "run_id", "unit_key", "breakdown_key"];
const columnsOf = (table, list) => list.map((name) => ({ kind: "column", name: `${table}.${name}`, table, type: name === "date_key" ? "date" : name.startsWith("value") ? "number" : "text", description: `Meaning of ${name}`, empty: { value: 0.0213, value_common_unit: 0.0842, status_key: 0.0002 }[name] ?? 0 }));
const table = (name, more = {}) => ({ kind: "table", name, name_en: "Prices, monthly", row: "one value per indicator, area, month and source", rows: 18204551, sources: ["gus_bdl", "eurostat"], publisher: "Statistics Poland", terms: "Free use with credit.", state: "good", dates: { data: "2026-12-19", checked: "2026-12-21", changed: "2026-12-20" }, checks: { passed: 14, run: "2026-12-21T02:24:00Z", failed: [] }, ...more });
const NAME = "gold.fact_prices_monthly";
const catalogue = (entry) => ({ [CATALOGUE]: { made: "2026-12-27T03:42:00Z", entries: [{ kind: "source", name: "gus_bdl", name_en: "Local Data Bank" }, table("silver.other", { name_en: "Other" }), ...columnsOf("silver.other", ["x"]), entry, ...columnsOf(entry.name, names)] } });
const failed = { passed: 14, run: "2026-12-26T02:24:00Z", failed: [{ name: "fact_grain", text: "3 values twice", since: "2026-12-26" }] };
const origin = `export default ({ name, onOpen }) => {
  if (globalThis.originBroken) throw new Error("503");
  return <p>origin of {name} <button onClick={() => onOpen("silver.dbw")}>step table</button> <button onClick={() => onOpen("source:gus_bdl")}>step source</button></p>;
};`;

const cases = new Cases();
// Origin of CAT-007 is replaced, so that this check does not depend on what it reads.
const first = once(() => mount({ page: "src/tablepage/page.tsx", visit: `/table/${NAME}`, files: catalogue(table(NAME)), extra: { "catalogue/origin/Origin.tsx": origin } }));
const visit = async (files, name = NAME) => (await first()).again({ files, visit: `/table/${name}` });
const region = (screen, name) => screen.page.getByRole("region", { name, exact: true });
const read = async (screen, name) => plain(await region(screen, name).innerText());

await cases.same("S-PORT-018-1", 'fact_prices_monthly => "one value per indicator, area, month and source", 11 columns', async () => {
  const screen = await first();
  await region(screen, "Columns").waitFor();
  const text = await screen.text();
  return [text.includes("One row is one value per indicator, area, month and source."), text.includes(NAME), await region(screen, "Columns").locator("tbody tr").count(), plain(await screen.page.getByRole("heading", { level: 1 }).innerText())];
}, [true, true, 11, "Prices, monthly"]);
await cases.same("S-PORT-018-1", "type, meaning and share of empty values, in the order of the table", async () => (await region(await first(), "Columns").locator("tbody tr").allInnerTexts()).map(plain).slice(0, 6), [
  "geography_key text Meaning of geography_key 0 %",
  "date_key date Meaning of date_key 0 %",
  "measure_key text Meaning of measure_key 0 %",
  "value number Meaning of value 2.1 %",
  "value_common_unit number Meaning of value_common_unit 8.4 %",
  "status_key text Meaning of status_key under 0.1 %",
]);
await cases.same("S-PORT-018-1", "source, terms, dates and checks", async () => {
  const screen = await first();
  const all = [["Source", ["gus_bdl", "eurostat", "Statistics Poland", "Free use with credit."]], ["Freshness", ["19 Dec", "21 Dec", "20 Dec"]], ["Checks", ["14 of 14 passed"]]];
  const missing = [];
  for (const [name, words] of all) for (const w of words) if (!(await read(screen, name)).includes(w)) missing.push(`${name}: ${w}`);
  return [missing, await region(screen, "Source").getByRole("link", { name: "gus_bdl" }).getAttribute("href"), await region(screen, "Failed checks").count(), (await screen.text()).includes("No rows yet")];
}, [[], "/source/gus_bdl", 0, false]);
await cases.same("S-PORT-018-1", "a name without its layer, and one that does not exist", async () => {
  const short = await visit(catalogue(table(NAME)), "fact_prices_monthly");
  await region(short, "Columns").waitFor();
  return [plain(await short.page.getByRole("heading", { level: 1 }).innerText()), await (await visit(catalogue(table(NAME)), "gold.x")).says("There is no table gold.x.")];
}, ["Prices, monthly", true]);
await cases.same("S-PORT-018-1", "a column without its share, a table without checks", async () => {
  const files = catalogue(table(NAME, { checks: undefined }));
  delete files[CATALOGUE].entries.find((e) => e.name === `${NAME}.value`).empty;
  const screen = await visit(files);
  await region(screen, "Columns").waitFor();
  return [(await region(screen, "Columns").locator("tbody tr").allInnerTexts()).map(plain)[3], screen.errors];
}, ["value number Meaning of value", []]);

await cases.same("S-PORT-018-2", 'fact_grain => "3 values twice, since 26 Dec"', async () => {
  const screen = await visit(catalogue(table(NAME, { checks: failed })));
  const text = await read(screen, "Failed checks");
  const order = await screen.page.getByRole("region").evaluateAll((all) => all.map((r) => r.getAttribute("aria-label")));
  return [text.includes("fact_grain: 3 values twice, since 26 Dec"), order[0], (await read(screen, "Checks")).includes("14 of 15 passed")];
}, [true, "Failed checks", true]);

await cases.same("S-PORT-018-3", '0 rows => "No rows yet"', async () => {
  const screen = await visit(catalogue(table(NAME, { rows: 0 })));
  return [await screen.says("No rows yet"), await region(screen, "Columns").locator("tbody tr").count()];
}, [true, 11]);

await cases.same("S-PORT-018-4", '503 => 1 part "could not be read"', async () => {
  const screen = await first();
  await screen.context.addInitScript(() => (globalThis.originBroken = true));
  await screen.page.reload();
  await region(screen, "Made from, used for").getByText(/could not be read/i).waitFor();
  const parts = await screen.page.getByRole("region").allInnerTexts();
  return [`${parts.filter((t) => /could not be read/i.test(t)).length} part "could not be read"`, await region(screen, "Columns").locator("tbody tr").count()];
}, ['1 part "could not be read"', 11]);
await cases.same("S-PORT-018-4", "a step that is opened leads to its page", async () => {
  const gone = [];
  for (const step of ["step table", "step source"]) {
    const screen = await visit(catalogue(table(NAME)));
    await region(screen, "Made from, used for").getByRole("button", { name: step }).click();
    gone.push(new URL(screen.page.url()).pathname);
  }
  return gone;
}, ["/table/silver.dbw", "/source/gus_bdl"]);
await cases.same("S-PORT-018-4", "the whole list cannot be read", async () => (await visit({ [CATALOGUE]: BROKEN })).says("The table could not be read."), true);

await cases.same("S-PORT-018-1", "everyone can use it: no barrier that a script finds", async () => barriers(await first()), []);
await cases.same("S-PORT-018-1", "the same while no answer has come: the page stands there and says that it waits", async () => barriers(await (await first()).again({ answers: silence })), []);
await cases.end();
