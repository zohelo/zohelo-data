/** The files of a table that is seen (EXPL-013). */
export type Kind = "xlsx" | "csv-pl" | "csv";

export interface SavedTable {
  title: string;
  columns: string[];
  /** A number, a text, or the code of a value that is not there. */
  rows: (number | string)[][];
  about: { credit: string; units: string; codes: Record<string, string>; date: string; link: string };
}

/** csv-pl: UTF-8 with mark, semicolon, decimal comma. csv: UTF-8, comma, decimal point. xlsx: two sheets. */
export declare function save(table: SavedTable, kind: Kind): Promise<Blob>;

/**
 * Adds files to a saved table (codebook, citation, Parquet), all in one zip; used by the kit. The table is table.csv, only the line of
 * names and the rows, without "about", or table.xlsx. The same input gives the same bytes: no time of day in the zip.
 */
export declare function saveWith(table: SavedTable, kind: Kind, files: Record<string, string | Uint8Array>): Promise<Blob>;
