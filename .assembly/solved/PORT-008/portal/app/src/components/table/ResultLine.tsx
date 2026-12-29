/** The line under a result: state, time, rows, columns and whether it was cut (PORT-008). */
import type { QueryResult } from "@/store/types";

const numbers = new Intl.NumberFormat("en-US");

/** A time in seconds with one decimal; under 0.1 s when it is shorter. */
function seconds(ms: number): string {
  return ms < 100 ? "under 0.1 s" : `${(ms / 1000).toFixed(1)} s`;
}

/** The number with its word in the singular or the plural. */
function counted(n: number, one: string, many: string): string {
  return `${numbers.format(n)} ${n === 1 ? one : many}`;
}

/** The words of a finished query. */
function finished(result: QueryResult, total?: number): string {
  if (result.error) return "The query failed";
  const done = result.durationMs === undefined ? "Done" : `Done in ${seconds(result.durationMs)}`;
  if (result.truncated) {
    const outOf = total === undefined ? "" : ` of ${numbers.format(total)}`;
    return `${done}, ${counted(result.columns.length, "column", "columns")}. Cut at row ${numbers.format(result.rowCount)}${outOf}`;
  }
  if (result.rowCount === 0) return `${done}. The query returned no rows`;
  return `${done}, ${counted(result.rowCount, "row", "rows")}, ${counted(result.columns.length, "column", "columns")}`;
}

export default function ResultLine({ result, running, total }: {
  /** Left out while the query runs. */
  result?: QueryResult;
  running?: { rows: number; elapsedMs: number };
  /** Number of rows of the whole result, when it was cut and could be counted. */
  total?: number;
}) {
  if (running) {
    return <div role="status">{`Running for ${seconds(running.elapsedMs)}, ${counted(running.rows, "row", "rows")} so far`}</div>;
  }
  if (!result) return null;
  return <div role="status">{finished(result, total)}</div>;
}
