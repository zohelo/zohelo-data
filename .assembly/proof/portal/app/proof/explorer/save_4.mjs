/*
Scenario check of EXPL-043: save and copy a table.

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

import { Cases } from "../browser.mjs";

import { file, first, saved, unpack } from '../worlds/explorer_save.mjs';

const PROVES = ["portal/app/src/explorer/save/save.ts", "portal/app/src/explorer/save/Save.tsx", "portal/app/src/explorer/table/page.tsx"];

const cases = new Cases();

await cases.same("S-EXPL-043-2", "both files of the page, and with more files in one zip, the same bytes each time", async () => {
  const [polish, other] = [await saved("CSV for a Polish Excel"), await saved("CSV, international")];
  const more = { "codebook.csv": "a,b", "data.parquet": "x" };
  const [one, two] = [await file("csv", more), await file("csv", more)];
  const parts = unpack(one);
  return [polish.name, polish.body.toString("utf8").startsWith("\ufeffArea;2016;"), other.name, other.body.toString("utf8").startsWith("Area,2016,"), Object.keys(parts), parts["table.csv"].toString("utf8").trim().split("\r\n").length, one.equals(two), Object.keys(unpack(await file("xlsx", more)))[0]];
}, ["births.csv", true, "births.csv", true, ["table.csv", "codebook.csv", "data.parquet"], 3, true, "table.xlsx"]);
await cases.same("S-EXPL-043-2", "copied for Excel, and the link", async () => {
  const screen = await first();
  const read = () => screen.page.evaluate(() => navigator.clipboard.readText());
  await screen.page.getByRole("button", { name: "Copy for Excel" }).click();
  const said = await screen.says("Copied");
  const text = await read();
  const cells = text.split("\n").find((row) => row.startsWith("Poland\t"))?.split("\t") ?? [];
  await screen.page.getByRole("button", { name: "Copy link" }).click();
  return [said, cells.length, cells.at(-1), text.includes("downloaded 23 Dec 2026"), await screen.says("Link copied"), (await read()) === screen.page.url()];
}, [true, 11, "c", true, true, true]);

await cases.end();
