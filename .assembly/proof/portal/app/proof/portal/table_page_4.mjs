/*
Scenario check of PORT-054: the page of a table.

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
import { barriers, Cases, silence } from "../browser.mjs";
import { NAME, catalogue, first, region, table, visit } from '../worlds/portal_table_page.mjs';

const PROVES = ["portal/app/src/tablepage/page.tsx", "portal/app/src/tablepage/*", "portal/app/functions/api/table.js"];

const cases = new Cases();

await cases.same("S-PORT-054-4", '503 => 1 part "could not be read"', async () => {
  const screen = await first();
  await screen.context.addInitScript(() => (globalThis.originBroken = true));
  await screen.page.reload();
  await region(screen, "Made from, used for").getByText(/could not be read/i).waitFor();
  const parts = await screen.page.getByRole("region").allInnerTexts();
  return [`${parts.filter((t) => /could not be read/i.test(t)).length} part "could not be read"`, await region(screen, "Columns").locator("tbody tr").count()];
}, ['1 part "could not be read"', 11]);
await cases.same("S-PORT-054-4", "a step that is opened leads to its page", async () => {
  const gone = [];
  for (const step of ["step table", "step source"]) {
    const screen = await visit(catalogue(table(NAME)));
    await region(screen, "Made from, used for").getByRole("button", { name: step }).click();
    gone.push(new URL(screen.page.url()).pathname);
  }
  return gone;
}, ["/table/silver.dbw", "/source/gus_bdl"]);

await cases.same("S-PORT-054-1", "everyone can use it: no barrier that a script finds", async () => barriers(await first()), []);
await cases.same("S-PORT-054-1", "the same while no answer has come: the page stands there and says that it waits", async () => barriers(await (await first()).again({ answers: silence })), []);
await cases.end();
