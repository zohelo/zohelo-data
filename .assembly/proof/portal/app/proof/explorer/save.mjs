/*
Scenario check of EXPL-013: save and copy a table.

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
import { readFileSync } from "node:fs";
import { inflateRawSync } from "node:zlib";
import { barriers, Cases, mount, once, plain } from "../browser.mjs";
import { explorer, grid, value } from "../explorer.mjs";

const PROVES = ["portal/app/src/explorer/save/save.ts", "portal/app/src/explorer/save/Save.tsx", "portal/app/src/explorer/table/page.tsx"];

const cases = new Cases();
const unit = once(() =>
  mount({
    entry: `
      import { save, saveWith } from "@/explorer/save/save";
      const text = async (blob) => { let out = ""; for (const b of new Uint8Array(await blob.arrayBuffer())) out += String.fromCharCode(b); return btoa(out); };
      Object.assign(window, { fileOf: async (table, kind, files) => text(await (files ? saveWith(table, kind, files) : save(table, kind))) });`,
  })
);
const TABLE = { title: "Ludność", columns: ["Area", "2024", "2025"], rows: [["Łódź", 1234.5, "c"], ['a, "b"; c', 0, -0.25]], about: { credit: "Source: GUS, downloaded 23 Dec 2026", units: "persons", codes: { c: "secret" }, date: "2026-12-27", link: "https://data.example.com/explorer/m/x?a=1" } };
const file = async (kind, files, table = TABLE) => Buffer.from(await (await unit()).page.evaluate((a) => window.fileOf(...a), [table, kind, files]), "base64");

/** The parts of a zip file by name. */
function unpack(zip) {
  const parts = {};
  let at = zip.readUInt32LE(zip.lastIndexOf(Buffer.from("PK\u0005\u0006")) + 16);
  while (zip.readUInt32LE(at) === 0x02014b50) {
    const [how, size, name, extra, note, start] = [zip.readUInt16LE(at + 10), zip.readUInt32LE(at + 20), zip.readUInt16LE(at + 28), zip.readUInt16LE(at + 30), zip.readUInt16LE(at + 32), zip.readUInt32LE(at + 42)];
    const from = start + 30 + zip.readUInt16LE(start + 26) + zip.readUInt16LE(start + 28);
    const packed = zip.subarray(from, from + size);
    parts[zip.toString("utf8", at + 46, at + 46 + name)] = how ? inflateRawSync(packed) : packed;
    at += 46 + name + extra + note;
  }
  return parts;
}
const real = (text) => text.replace(/<[^>]*>/g, "").replaceAll("&lt;", "<").replaceAll("&gt;", ">").replaceAll("&quot;", '"').replaceAll("&apos;", "'").replaceAll("&amp;", "&");
/** The sheets by name; a number is a number, a text a text. */
function sheets(zip) {
  const parts = Object.fromEntries(Object.entries(unpack(zip)).map(([name, body]) => [name, body.toString("utf8")]));
  const texts = [...(parts["xl/sharedStrings.xml"] ?? "").matchAll(/<si>([\s\S]*?)<\/si>/g)].map((m) => real(m[1]));
  const links = Object.fromEntries([...parts["xl/_rels/workbook.xml.rels"].matchAll(/<Relationship [^>]*>/g)].map(([t]) => [/ Id="([^"]*)"/.exec(t)[1], / Target="\/?(?:xl\/)?([^"]*)"/.exec(t)[1]]));
  return Object.fromEntries(
    [...parts["xl/workbook.xml"].matchAll(/<sheet [^>]*>/g)].map(([t]) => {
      const rows = [...parts[`xl/${links[/ r:id="([^"]*)"/.exec(t)[1]]}`].matchAll(/<row [^>]*?(?:\/>|>([\s\S]*?)<\/row>)/g)].map(([, row = ""]) =>
        [...row.matchAll(/<c ([^>]*?)(?:\/>|>([\s\S]*?)<\/c>)/g)].map(([, head, body = ""]) => {
          const type = / t="(\w+)"/.exec(` ${head}`)?.[1];
          const raw = /<v>([\s\S]*?)<\/v>/.exec(body)?.[1];
          return type === "s" ? texts[Number(raw)] : type ? real(body) : raw === undefined ? "" : Number(raw);
        })
      );
      return [real(/ name="([^"]*)"/.exec(t)[1]), rows];
    })
  );
}
const ABOUT = [["Source", "Source: GUS, downloaded 23 Dec 2026"], ["Units", "persons"], ["c", "secret"], ["Date", "2026-12-27"], ["Link", "https://data.example.com/explorer/m/x?a=1"]];

const first = once(() => explorer("table/page", { visit: "/explorer/m/births", now: "2026-12-27T14:47:00+01:00", special: { values: { "births|PL|2025|sex=_T": [null, "secret"] } } }));
const saved = async (entry) => {
  const screen = await first();
  await grid(screen);
  await screen.page.getByRole("button", { name: "Save", exact: true }).click();
  const [download] = await Promise.all([screen.page.waitForEvent("download", { timeout: 15_000 }), screen.page.getByRole("menuitem", { name: entry }).click()]);
  return { name: download.suggestedFilename(), body: readFileSync(await download.path()) };
};
const excel = once(() => saved("Excel"));

await cases.same("S-EXPL-013-1", "17 x 10 => 2 sheets", async () => {
  const { name, body } = await excel();
  const all = sheets(body);
  const data = all.Data ?? [];
  return [`${Object.keys(all).length} sheets`, Object.keys(all), name, data.length, data[0], data[1], data[2]?.length, data[1]?.[9] === value("births", "PL", "2024", "sex=_T")];
}, ["2 sheets", ["Data", "About"], "births.xlsx", 18, ["Area", ...Array.from({ length: 10 }, (_, n) => String(2016 + n))], ["Poland", ...Array.from({ length: 9 }, (_, n) => value("births", "PL", String(2016 + n), "sex=_T")), "c"], 11, true]);
await cases.same("S-EXPL-013-1", "credit, units, codes, date and link", async () => {
  const lines = Object.fromEntries(sheets((await excel()).body).About ?? []);
  return [(lines.Source ?? "").startsWith("Source: GUS, downloaded 23 Dec 2026"), (lines.Source ?? "").includes("Free use with credit."), lines.Units, lines.c, lines.Date, lines.Link === (await first()).page.url()];
}, [true, true, "persons", "secret", "2026-12-27", true]);

await cases.same("S-EXPL-013-2", "1234.5 in Łódź, Polish CSV in Polish Excel => the number 1234,5 and Łódź", async () => (await file("csv-pl")).toString("utf8").split("\r\n").slice(0, 5), ["\ufeffArea;2024;2025", "Łódź;1234,5;c", '"a, ""b""; c";0;-0,25', "", "Source;Source: GUS, downloaded 23 Dec 2026"]);
await cases.same("S-EXPL-013-2", "the same, international CSV in Python => 1234.5 and Łódź", async () => (await file("csv")).toString("utf8").replace(/\r\n$/, "").split("\r\n"), ["Area,2024,2025", "Łódź,1234.5,c", '"a, ""b""; c",0,-0.25', "", 'Source,"Source: GUS, downloaded 23 Dec 2026"', "Units,persons", "c,secret", "Date,2026-12-27", "Link,https://data.example.com/explorer/m/x?a=1"]);
await cases.same("S-EXPL-013-2", "the Excel file: numbers are numbers in every language", async () => {
  const { Data, About } = sheets(await file("xlsx"));
  return [Data, About];
}, [[["Area", "2024", "2025"], ["Łódź", 1234.5, "c"], ['a, "b"; c', 0, -0.25]], ABOUT]);
await cases.same("S-EXPL-013-2", "both files of the page, and with more files in one zip, the same bytes each time", async () => {
  const [polish, other] = [await saved("CSV for a Polish Excel"), await saved("CSV, international")];
  const more = { "codebook.csv": "a,b", "data.parquet": "x" };
  const [one, two] = [await file("csv", more), await file("csv", more)];
  const parts = unpack(one);
  return [polish.name, polish.body.toString("utf8").startsWith("\ufeffArea;2016;"), other.name, other.body.toString("utf8").startsWith("Area,2016,"), Object.keys(parts), parts["table.csv"].toString("utf8").trim().split("\r\n").length, one.equals(two), Object.keys(unpack(await file("xlsx", more)))[0]];
}, ["births.csv", true, "births.csv", true, ["table.csv", "codebook.csv", "data.parquet"], 3, true, "table.xlsx"]);
await cases.same("S-EXPL-013-2", "copied for Excel, and the link", async () => {
  const screen = await first();
  const read = () => screen.page.evaluate(() => navigator.clipboard.readText());
  await screen.page.getByRole("button", { name: "Copy for Excel" }).click();
  const said = await screen.says("Copied");
  const text = await read();
  const cells = text.split("\n").find((row) => row.startsWith("Poland\t"))?.split("\t") ?? [];
  await screen.page.getByRole("button", { name: "Copy link" }).click();
  return [said, cells.length, cells.at(-1), text.includes("downloaded 23 Dec 2026"), await screen.says("Link copied"), (await read()) === screen.page.url()];
}, [true, 11, "c", true, true, true]);

await cases.same("S-EXPL-013-3", 'secret => "c"', async () => {
  const lines = (await saved("CSV, international")).body.toString("utf8").split("\r\n");
  const poland = lines.find((text) => text.startsWith("Poland,")).split(",");
  return [poland.at(-1), plain(lines.find((text) => text.startsWith("c,")))];
}, ["c", "c,secret"]);
await cases.same("S-EXPL-013-1", "everyone can use it: no barrier that a script finds", async () => {
  const screen = await (await first()).again();
  await grid(screen);
  await screen.page.getByRole("button", { name: "Save", exact: true }).click();
  await screen.page.getByRole("menuitem").first().waitFor();
  return barriers(screen);
}, []);
await cases.end();
