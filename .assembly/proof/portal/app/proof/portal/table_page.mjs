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

A function is a file like portal/app/functions/api/measures.js: export async function onRequestGet({ request, env }).
env.LAKEHOUSE.get("<path>") gives null when there is no such file, else an object with json(), text() and body; it throws
when the storage does not answer. The answer is JSON with "cache-control": "no-store". functions/_middleware.js has
checked the sign-in before, so a function does nothing for it.
*/
import { BROKEN, Cases, plain } from "../browser.mjs";
import { CATALOGUE, NAME, catalogue, first, region, table, visit } from '../worlds/portal_table_page.mjs';

const PROVES = ["portal/app/functions/api/table.js", "portal/app/src/tablepage/page.tsx", "portal/app/src/tablepage/*"];

const cases = new Cases();

await cases.same("S-PORT-018-1", 'fact_prices_monthly => "one value per indicator, area, month and source", 11 columns', async () => {
  const screen = await first();
  await region(screen, "Columns").waitFor();
  const text = await screen.text();
  return [text.includes("One row is one value per indicator, area, month and source."), text.includes(NAME), await region(screen, "Columns").locator("tbody tr").count(), plain(await screen.page.getByRole("heading", { level: 1 }).innerText())];
}, [true, true, 11, "Prices, monthly"]);
await cases.same("S-PORT-018-1", "a name without its layer, and one that does not exist", async () => {
  const short = await visit(catalogue(table(NAME)), "fact_prices_monthly");
  await region(short, "Columns").waitFor();
  return [plain(await short.page.getByRole("heading", { level: 1 }).innerText()), await (await visit(catalogue(table(NAME)), "gold.x")).says("There is no table gold.x.")];
}, ["Prices, monthly", true]);

await cases.same("S-PORT-018-4", "the whole list cannot be read", async () => (await visit({ [CATALOGUE]: BROKEN })).says("The table could not be read."), true);

await cases.end();
