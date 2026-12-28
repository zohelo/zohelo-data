/*
Scenario check of EXPL-042: save and copy a table.

Written by the architect before the code. The parts:

  src/explorer/save/save.ts     the names of .assembly/agreed/portal/app/src/explorer/save/save.ts
      csv        UTF-8 without a mark, comma, decimal point, lines end with "\r\n": the names of the columns, the rows, an empty line, then `about` as lines of two cells: Source, Units, one line
                 for every code ("c", "secret"), Date, Link. A text with the separator, a quote or a line break stands in quotes, quotes doubled. Without `about` in saveWith().
      csv-pl     the same with the mark U+FEFF, semicolon and decimal comma
      xlsx       with write-excel-file: the sheet "Data" with the names and the rows, numbers as numbers, codes as texts, no lines above the names; the sheet "About" with the same lines of two cells
      saveWith   a zip without compression (jszip is not used: it goes with exceljs), names in the order: the table, then the files as given
  src/explorer/save/Save.tsx    on the page of the table, right of the title:
      "Save"               a button that opens a menu (role="menu") with "Excel", "CSV for a Polish Excel", "CSV, international". The browser saves <id>.xlsx or <id>.csv; the table is the one that
                           is seen, with its layout: heads that stand one inside the other are joined with ", ", a total row included, numbers with all their decimals, never the shown text
      "Copy for Excel"     copyCells() with the choices kept for the result table, then an empty line and the lines of `about`; then "Copied" in an element with role="status"
      "Copy link"          the address of the page; then "Link copied"
      about      credit: "Source: GUS, downloaded 23 Dec 2026" (publisher and day `loaded` of the block; more publishers with ", " between them; what ACCESS-007 adds stands in `terms` of the block and
                 follows after ". ");  units: "persons", with several measures "<name>: <unit>; ...";  codes: only those that are seen;  date: today;  link: the full address of the page
*/

import { barriers, Cases, plain } from "../browser.mjs";
import { grid, value } from "../explorer.mjs";
import { excel, first, saved, sheets } from '../worlds/explorer_save.mjs';

const PROVES = ["portal/app/src/explorer/table/page.tsx", "portal/app/src/explorer/save/Save.tsx", "portal/app/src/explorer/save/save.ts"];

const cases = new Cases();

await cases.same("S-EXPL-042-1", "17 x 10 => 2 sheets", async () => {
  const { name, body } = await excel();
  const all = sheets(body);
  const data = all.Data ?? [];
  return [`${Object.keys(all).length} sheets`, Object.keys(all), name, data.length, data[0], data[1], data[2]?.length, data[1]?.[9] === value("births", "PL", "2024", "sex=_T")];
}, ["2 sheets", ["Data", "About"], "births.xlsx", 18, ["Area", ...Array.from({ length: 10 }, (_, n) => String(2016 + n))], ["Poland", ...Array.from({ length: 9 }, (_, n) => value("births", "PL", String(2016 + n), "sex=_T")), "c"], 11, true]);
await cases.same("S-EXPL-042-1", "credit, units, codes, date and link", async () => {
  const lines = Object.fromEntries(sheets((await excel()).body).About ?? []);
  return [(lines.Source ?? "").startsWith("Source: GUS, downloaded 23 Dec 2026"), (lines.Source ?? "").includes("Free use with credit."), lines.Units, lines.c, lines.Date, lines.Link === (await first()).page.url()];
}, [true, true, "persons", "secret", "2026-12-27", true]);

await cases.same("S-EXPL-042-3", 'secret => "c"', async () => {
  const lines = (await saved("CSV, international")).body.toString("utf8").split("\r\n");
  const poland = lines.find((text) => text.startsWith("Poland,")).split(",");
  return [poland.at(-1), plain(lines.find((text) => text.startsWith("c,")))];
}, ["c", "c,secret"]);
await cases.same("S-EXPL-042-1", "everyone can use it: no barrier that a script finds", async () => {
  const screen = await (await first()).again();
  await grid(screen);
  await screen.page.getByRole("button", { name: "Save", exact: true }).click();
  await screen.page.getByRole("menuitem").first().waitFor();
  return barriers(screen);
}, []);
await cases.end();
