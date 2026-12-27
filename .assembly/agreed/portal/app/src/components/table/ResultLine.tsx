/** The line under a result (PORT-008); PORT-010 adds copying to it. */
import type { QueryResult } from "@/store/types";

export default function ResultLine(props: {
  /** Left out while the query runs. */
  result?: QueryResult;
  running?: { rows: number; elapsedMs: number };
  /** Number of rows of the whole result, when it was cut and could be counted. */
  total?: number;
}): JSX.Element;
