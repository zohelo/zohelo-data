/** The line under a result: state, time, rows, columns and whether it was cut (PORT-008). */
import type { QueryResult } from "@/store/types";

/** Times below this many milliseconds read "under 0.1 s". */
const UNDER_TENTH_MS = 100;

const fmt = (n: number): string => n.toLocaleString("en-US");

const plural = (n: number, word: string): string => `${fmt(n)} ${word}${n === 1 ? "" : "s"}`;

const seconds = (ms: number): string => (ms < UNDER_TENTH_MS ? "under 0.1 s" : `${(ms / 1000).toFixed(1)} s`);

function runningText(running: { rows: number; elapsedMs: number }): string {
  return `Running for ${seconds(running.elapsedMs)}, ${fmt(running.rows)} rows so far`;
}

function resultText(result: QueryResult, total?: number): string {
  if (result.error) return "The query failed";
  const head = typeof result.durationMs === "number" ? `Done in ${seconds(result.durationMs)}` : "Done";
  const columns = plural(result.columns.length, "column");
  if (result.rowCount === 0) return `${head}. The query returned no rows`;
  if (result.truncated) {
    const of = total === undefined ? "" : ` of ${fmt(total)}`;
    return `${head}, ${columns}. Cut at row ${fmt(result.rowCount)}${of}`;
  }
  return `${head}, ${plural(result.rowCount, "row")}, ${columns}`;
}

export default function ResultLine({
  result,
  running,
  total,
}: {
  /** Left out while the query runs. */
  result?: QueryResult;
  running?: { rows: number; elapsedMs: number };
  /** Number of rows of the whole result, when it was cut and could be counted. */
  total?: number;
}) {
  const text = running ? runningText(running) : result ? resultText(result, total) : null;
  if (text === null) return null;
  return <p role="status" className="text-right text-sm tabular-nums">{text}</p>;
}
