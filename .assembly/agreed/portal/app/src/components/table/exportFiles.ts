/** Saving a result as a file (PORT-007 moves it out of DuckUItable.tsx, PORT-009 changes what is written). */
export type Format = "csv" | "json" | "xlsx" | "parquet";

export interface Way {
  format: Format;
  /** The entry of the menu: "Export as CSV", "Export as JSON", "Export as Excel (XLSX)", "Export as Parquet". */
  label: string;
  /** Why it is not offered. The menu shows the entry switched off with this text. */
  refused?: string;
}

/** The entries of the menu in the order above, for a result with so many rows. */
export declare function ways(rowCount: number): Way[];

/** The content of the file. CSV holds the columns in `columns`, the others every column of the rows. */
export declare function fileOf(format: Format, rows: Record<string, unknown>[], columns: string[]): Promise<Blob>;
