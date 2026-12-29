/*
Scenario check of PORT-052: the page of a table.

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
import { Cases, plain } from "../browser.mjs";
import { CATALOGUE, NAME, catalogue, first, region, table, visit } from '../worlds/portal_table_page.mjs';

const PROVES = ["portal/app/src/tablepage/Columns.tsx", "portal/app/src/tablepage/page.tsx", "portal/app/src/tablepage/*", "portal/app/functions/api/table.js"];

const cases = new Cases();

await cases.same("S-PORT-052-1", "type, meaning and share of empty values, in the order of the table", async () => {
  const columns = region(await first(), "Columns");
  await columns.waitFor();
  return (await columns.locator("tbody tr").allInnerTexts()).map(plain).slice(0, 6);
}, [
  "geography_key text Meaning of geography_key 0 %",
  "date_key date Meaning of date_key 0 %",
  "measure_key text Meaning of measure_key 0 %",
  "value number Meaning of value 2.1 %",
  "value_common_unit number Meaning of value_common_unit 8.4 %",
  "status_key text Meaning of status_key under 0.1 %",
]);
await cases.same("S-PORT-052-1", "a column without its share, a table without checks", async () => {
  const files = catalogue(table(NAME, { checks: undefined }));
  delete files[CATALOGUE].entries.find((e) => e.name === `${NAME}.value`).empty;
  const screen = await visit(files);
  await region(screen, "Columns").waitFor();
  return [(await region(screen, "Columns").locator("tbody tr").allInnerTexts()).map(plain)[3], screen.errors];
}, ["value number Meaning of value", []]);

await cases.end();
