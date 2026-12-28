/*
What the checks of EXPL-013 and its other parts build: the given data and how a page is read.

Written by the architect before the code; it holds no case itself.
*/

import { readFileSync } from "node:fs";
import { inflateRawSync } from "node:zlib";
import { mount, once } from "../browser.mjs";
import { explorer, grid } from "../explorer.mjs";
export const unit = once(() =>
  mount({
    entry: `
      import { save, saveWith } from "@/explorer/save/save";
      const text = async (blob) => { let out = ""; for (const b of new Uint8Array(await blob.arrayBuffer())) out += String.fromCharCode(b); return btoa(out); };
      Object.assign(window, { fileOf: async (table, kind, files) => text(await (files ? saveWith(table, kind, files) : save(table, kind))) });`,
  })
);
export const TABLE = { title: "Ludność", columns: ["Area", "2024", "2025"], rows: [["Łódź", 1234.5, "c"], ['a, "b"; c', 0, -0.25]], about: { credit: "Source: GUS, downloaded 23 Dec 2026", units: "persons", codes: { c: "secret" }, date: "2026-12-27", link: "https://data.example.com/explorer/m/x?a=1" } };
export const file = async (kind, files, table = TABLE) => Buffer.from(await (await unit()).page.evaluate((a) => window.fileOf(...a), [table, kind, files]), "base64");

/** The parts of a zip file by name. */
export function unpack(zip) {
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
export const real = (text) => text.replace(/<[^>]*>/g, "").replaceAll("&lt;", "<").replaceAll("&gt;", ">").replaceAll("&quot;", '"').replaceAll("&apos;", "'").replaceAll("&amp;", "&");
/** The sheets by name; a number is a number, a text a text. */
export function sheets(zip) {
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
export const ABOUT = [["Source", "Source: GUS, downloaded 23 Dec 2026"], ["Units", "persons"], ["c", "secret"], ["Date", "2026-12-27"], ["Link", "https://data.example.com/explorer/m/x?a=1"]];

export const first = once(() => explorer("table/page", { visit: "/explorer/m/births", now: "2026-12-27T14:47:00+01:00", special: { values: { "births|PL|2025|sex=_T": [null, "secret"] } } }));
export const saved = async (entry) => {
  const screen = await first();
  await grid(screen);
  await screen.page.getByRole("button", { name: "Save", exact: true }).click();
  const [download] = await Promise.all([screen.page.waitForEvent("download", { timeout: 15_000 }), screen.page.getByRole("menuitem", { name: entry }).click()]);
  return { name: download.suggestedFilename(), body: readFileSync(await download.path()) };
};
export const excel = once(() => saved("Excel"));
