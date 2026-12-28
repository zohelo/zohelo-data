/*
Scenario check of PORT-053: the page of a table.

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
import { Cases } from "../browser.mjs";
import { NAME, catalogue, failed, first, read, region, table, visit } from '../worlds/portal_table_page.mjs';

const PROVES = ["portal/app/src/tablepage/page.tsx", "portal/app/src/tablepage/*", "portal/app/functions/api/table.js"];

const cases = new Cases();

await cases.same("S-PORT-053-1", "source, terms, dates and checks", async () => {
  const screen = await first();
  const all = [["Source", ["gus_bdl", "eurostat", "Statistics Poland", "Free use with credit."]], ["Freshness", ["19 Dec", "21 Dec", "20 Dec"]], ["Checks", ["14 of 14 passed"]]];
  const missing = [];
  for (const [name, words] of all) for (const w of words) if (!(await read(screen, name)).includes(w)) missing.push(`${name}: ${w}`);
  return [missing, await region(screen, "Source").getByRole("link", { name: "gus_bdl" }).getAttribute("href"), await region(screen, "Failed checks").count(), (await screen.text()).includes("No rows yet")];
}, [[], "/source/gus_bdl", 0, false]);

await cases.same("S-PORT-053-2", 'fact_grain => "3 values twice, since 26 Dec"', async () => {
  const screen = await visit(catalogue(table(NAME, { checks: failed })));
  const text = await read(screen, "Failed checks");
  const order = await screen.page.getByRole("region").evaluateAll((all) => all.map((r) => r.getAttribute("aria-label")));
  return [text.includes("fact_grain: 3 values twice, since 26 Dec"), order[0], (await read(screen, "Checks")).includes("14 of 15 passed")];
}, [true, "Failed checks", true]);

await cases.same("S-PORT-053-3", '0 rows => "No rows yet"', async () => {
  const screen = await visit(catalogue(table(NAME, { rows: 0 })));
  return [await screen.says("No rows yet"), await region(screen, "Columns").locator("tbody tr").count()];
}, [true, 11]);

await cases.end();
