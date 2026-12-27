/** One row per area and period, one column per variable (KITS-003). */
import type { Line } from "../explorer/list/filters";
import type { Value } from "../explorer/values/read";

/** A chosen measure. `convert` and `told` are set by Columns.tsx when its values become coarser (KITS-004). */
export interface Column {
  /** The name in the file, from columnNames. */
  name: string;
  line: Line;
  convert?: (values: Value[]) => Value[];
  /** "average of months"; left out when the values stay as they are. */
  told?: string;
}

export interface Tidy {
  /** "area", "period", then the names of the variables. */
  columns: string[];
  rows: (string | number | null)[][];
  /** Every cell with a code, also a number with one, such as "provisional" or "11 of 12 months". */
  codes: { area: string; period: string; column: string; code: string }[];
}

/** The id of a KPI; for another measure its name_en in small letters with "_" for all that is no letter or digit, 40
 *  signs at most. The second of two equal names gets "_2". */
export declare function columnNames(lines: Line[]): string[];

/** All periods of these years, "2024", "2024-S1", "2024-Q1", "2024-01", in order. */
export declare function periodsOf(from: number, to: number, frequency: string): string[];

/** Every area with every period, in the given order. A value that is null or not there is null in its row, with its code;
 *  without a code it is "missing". A value of 0 stays 0. */
export declare function tidy(parts: { name: string; values: Value[] }[], areas: string[], periods: string[]): Tidy;

/** The table as Parquet: area as text, period as date (its first day), the variables as double. Made with DuckDB
 *  (initializeWasmConnection of services/duckdb/wasmConnection.ts), which is loaded only when it is needed. */
export declare function toParquet(table: Tidy): Promise<Uint8Array>;
