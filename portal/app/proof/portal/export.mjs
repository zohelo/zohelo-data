/*
Scenario check of PORT-009: a result is saved as a file.

Written by the architect before the code. The parts:

  src/components/table/exportFiles.ts   the names of .assembly/agreed/portal/app/src/components/table/exportFiles.ts. Changed:
        Excel         written with write-excel-file, one sheet "Data", the first row holds the names. A Date is a date in Excel: shown
                      as yyyy-mm-dd when every value of the column is midnight UTC, else as yyyy-mm-dd hh:mm:ss, the same day and hour
                      as in UTC. number and bigint are numbers; a bigint above 2^53 is text, so that no digit is lost. true and false stay.
                      Empty stays empty. Anything else is text.
        CSV           a text with a comma, a quote or a line break stands in quotes.
        ways()        Excel is refused above 1,000,000 rows:  Excel holds at most 1,000,000 rows. Take CSV or Parquet.
  package.json, package-lock.json       exceljs goes, and with it unzipper. No package has a weakness of level high or critical: before you
                      end, `npm audit --audit-level=high` must say 0. This check has no network; it holds the versions against the
                      list below, which npm audit gave on 27 December 2026.
*/
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { inflateRawSync } from "node:zlib";
import { APP, Cases, mount, once, plain } from "../browser.mjs";

const PROVES = ["portal/app/src/components/table/exportFiles.ts", "portal/app/package.json", "portal/app/package-lock.json"];

/** Known weaknesses of level high or critical: name, last version that has it. */
const KNOWN = [["unzipper", "0.12.4", "high"]];

const cases = new Cases();
const first = once(() =>
  mount({
    entry: `
      import { createRoot } from "react-dom/client";
      import Table from "@/components/table/DuckUItable";
      import * as files from "@/components/table/exportFiles";
      const day = (n, h = 0) => new Date(Date.UTC(2026, 11, n, h, 30 * Math.sign(h)));
      const rows = [
        { day: day(24), value: 1234.5, big: 12n, huge: 12345678901234567890n, at: day(24, 13), name: "ąę <&>", yes: true },
        { day: day(25), value: 2, big: 13n, huge: 1n, at: day(25), name: null, yes: false },
        { day: null, value: null, big: null, huge: 2n, at: null, name: 'a, "b"\\nc', yes: null },
      ];
      window.fileOf = async (format) => { const blob = await files.fileOf(format, rows, ["day", "value", "name"]); const bytes = new Uint8Array(await blob.arrayBuffer()); let text = ""; for (const b of bytes) text += String.fromCharCode(b); return btoa(text); };
      window.ways = (count) => files.ways(count);
      const count = Number(new URLSearchParams(location.search).get("rows") ?? 0);
      createRoot(document.getElementById("root")!).render(<div style={{ height: 600 }}><Table data={count ? Array.from({ length: count }, (_, n) => ({ n })) : rows} /></div>);`,
  })
);
const file = async (format) => Buffer.from(await (await first()).page.evaluate((f) => window.fileOf(f), format), "base64");

/** The parts of a zip file by name. */
function unpack(zip) {
  const parts = {};
  let at = zip.readUInt32LE(zip.lastIndexOf(Buffer.from("PK\u0005\u0006")) + 16);
  while (zip.readUInt32LE(at) === 0x02014b50) {
    const [how, size, name, extra, note, start] = [zip.readUInt16LE(at + 10), zip.readUInt32LE(at + 20), zip.readUInt16LE(at + 28), zip.readUInt16LE(at + 30), zip.readUInt16LE(at + 32), zip.readUInt32LE(at + 42)];
    const from = start + 30 + zip.readUInt16LE(start + 26) + zip.readUInt16LE(start + 28);
    const packed = zip.subarray(from, from + size);
    parts[zip.toString("utf8", at + 46, at + 46 + name)] = (how ? inflateRawSync(packed) : packed).toString("utf8");
    at += 46 + name + extra + note;
  }
  return parts;
}
const real = (text) => text.replace(/<[^>]*>/g, "").replaceAll("&lt;", "<").replaceAll("&gt;", ">").replaceAll("&quot;", '"').replaceAll("&amp;", "&");
/** The rows of the sheet; a cell is [kind, value]. */
const sheet = once(async () => {
  const parts = unpack(await file("xlsx"));
  const styles = parts["xl/styles.xml"];
  const formats = Object.fromEntries([...styles.matchAll(/<numFmt [^>]*>/g)].map(([t]) => [/numFmtId="(\d+)"/.exec(t)[1], /formatCode="([^"]*)"/.exec(t)[1]]));
  const looks = [...styles.slice(styles.indexOf("<cellXfs")).matchAll(/<xf [^>]*>/g)].map(([t]) => /numFmtId="(\d+)"/.exec(t)?.[1] ?? "0");
  const texts = [...(parts["xl/sharedStrings.xml"] ?? "").matchAll(/<si>([\s\S]*?)<\/si>/g)].map((m) => real(m[1]));
  const [name] = Object.keys(parts).filter((p) => /^xl\/worksheets\/sheet\d*\.xml$/.test(p));
  const rows = [...parts[name].matchAll(/<row [^>]*?(?:\/>|>([\s\S]*?)<\/row>)/g)].map(([, row = ""]) => {
    const cells = {};
    for (const [, head, body = ""] of row.matchAll(/<c ([^>]*?)(?:\/>|>([\s\S]*?)<\/c>)/g)) {
      const at = /r="([A-Z]+)/.exec(head)[1];
      const [type, value] = [/ t="(\w+)"/.exec(` ${head}`)?.[1], /<v>([\s\S]*?)<\/v>/.exec(body)?.[1]];
      const format = formats[looks[Number(/s="(\d+)"/.exec(head)?.[1] ?? 0)]] ?? "";
      if (type === "s") cells[at] = ["text", texts[Number(value)]];
      else if (type === "b") cells[at] = ["yes or no", value];
      else if (type) cells[at] = ["text", real(body)];
      else if (value !== undefined) cells[at] = [/y/i.test(format) ? `date ${format.toLowerCase()}` : "number", Number(value)];
    }
    return cells;
  });
  return { rows, names: /<sheet [^>]*name="([^"]*)"/.exec(parts["xl/workbook.xml"])[1] };
});
const kinds = async (row, places) => {
  const { rows } = await sheet();
  return places.map((p) => rows[row][p] ?? "empty");
};

await cases.same("S-PORT-009-1", "2026-12-24, 1234.5 => cell types date and number", async () => {
  const [[day], [number]] = await kinds(1, ["A", "B"]);
  return `cell types ${day.split(" ")[0]} and ${number}`;
}, "cell types date and number");
await cases.same("S-PORT-009-1", "3 rows under the names, the values are right", async () => [(await sheet()).names, (await sheet()).rows.length, await kinds(0, ["A", "B", "F"]), await kinds(1, ["A", "B"]), await kinds(2, ["A", "B"])], [
  "Data", 4, [["text", "day"], ["text", "value"], ["text", "name"]],
  [["date yyyy-mm-dd", 46380], ["number", 1234.5]],
  [["date yyyy-mm-dd", 46381], ["number", 2]],
]);
await cases.same("S-PORT-009-1", "time, whole and very large numbers, text, yes and no, empty", async () => [await kinds(1, ["C", "D", "E", "F", "G"]), await kinds(3, ["A", "B", "C", "F", "G"])], [
  [["number", 12], ["text", "12345678901234567890"], ["date yyyy-mm-dd hh:mm:ss", 46380.5625], ["text", "ąę <&>"], ["yes or no", "1"]],
  ["empty", "empty", "empty", ["text", 'a, "b"\nc'], "empty"],
]);
await cases.same("S-PORT-009-1", "CSV keeps a text with a comma, quotes and a line break in one cell", async () => (await file("csv")).toString("utf8"), 'day,value,name\n"2026-12-24 00:00:00",1234.5,ąę <&>\n"2026-12-25 00:00:00",2,\n,,"a, ""b""\nc"');

const reason = "Excel holds at most 1,000,000 rows. Take CSV or Parquet.";
await cases.same("S-PORT-009-2", `1,200,000 => "Excel holds at most 1,000,000 rows. Take CSV or Parquet."`, async () => {
  const screen = await (await first()).again({ visit: "/?rows=1200000" });
  await screen.page.getByRole("button", { name: "Export" }).click({ timeout: 40000 });
  const excel = screen.page.getByRole("menuitem", { name: /Excel/ });
  return [plain(await excel.innerText()).includes(reason), await excel.getAttribute("aria-disabled"), await screen.page.getByRole("menuitem", { name: /CSV$/ }).getAttribute("aria-disabled")];
}, [true, "true", null]);
await cases.same("S-PORT-009-2", "the border", async () => (await first()).page.evaluate(() => [1_000_000, 1_000_001].map((n) => window.ways(n).map((w) => [w.format, w.refused ?? ""]))), [
  [["csv", ""], ["json", ""], ["xlsx", ""], ["parquet", ""]],
  [["csv", ""], ["json", ""], ["xlsx", reason], ["parquet", ""]],
]);

const lock = readFileSync(join(APP, "package-lock.json"), "utf8");
const installed = Object.entries(JSON.parse(lock).packages).map(([path, { version }]) => [path.split("node_modules/").pop(), version]);
await cases.same("S-PORT-009-3", "package-lock.json => 0 matches", () => `${(`${lock}${readFileSync(join(APP, "package.json"), "utf8")}`.match(/exceljs|unzipper/g) ?? []).length} matches`, "0 matches");
await cases.same("S-PORT-009-3", "write-excel-file is there", () => installed.some(([name]) => name === "write-excel-file"), true);
const upTo = (version, last) => version.localeCompare(last, "en", { numeric: true }) <= 0;
await cases.same("S-PORT-009-4", "npm audit => high 0, critical 0", () => {
  const found = installed.flatMap(([name, version]) => KNOWN.filter(([n, last]) => n === name && upTo(version, last)));
  return `high ${found.filter(([, , level]) => level === "high").length}, critical ${found.filter(([, , level]) => level === "critical").length}`;
}, "high 0, critical 0");

await cases.end();
