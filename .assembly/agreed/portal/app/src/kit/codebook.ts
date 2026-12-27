/** What stands in a kit file (KITS-005). */
import type { Block } from "../explorer/measure/load";
import type { Citation } from "./citation";
import type { Column, Tidy } from "./tidy";

/** The columns of codebook.csv, in this order; warehouse/kit reads them by these names. */
export type Entry = Record<"name" | "label" | "unit" | "source" | "terms" | "load date" | "codes" | "share missing", string>;

/** One entry per column of the table, also for "area" and "period" (their share is "0", what does not fit them is "-").
 *  label: name_en, with ", average of months" when the column has `told`. codes: "missing: no value; secret: ..." of those
 *  that occur, "-" without any. share missing: percent with one decimal, "1.3". blocks: by the id of the measure. */
export declare function codebook(table: Tidy, columns: Column[], blocks: Record<string, Block>): Entry[];

/** CSV with a header line: UTF-8, comma, quotes where they are needed. */
export declare function toCsv(rows: Record<string, string>[]): string;

/** datapackage.json by the standard Data Package (https://datapackage.org, version 1): the resources table.csv and
 *  table.parquet with the schema of the columns, sources, contributors and version. */
export declare function dataPackage(table: Tidy, entries: Entry[], citation: Citation): object;
