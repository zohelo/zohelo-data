/** Totals of a table (EXPL-010). Asks kpis/missingMembers.ts for every total. */
import type { Value } from "../values/read";

/** The ways from the rule of a measure. */
export type Way = "sum" | "average" | "last";

export interface TotalRule {
  /** The ways that are allowed, the usual one first; empty: no total. */
  ways: Way[];
  /** For example "A rate cannot be added up."; shown when a way is not allowed. */
  reason: string;
}

export declare function total(
  values: Value[],
  members: number,
  rule: TotalRule,
  way?: Way
): { value: number; note: string } | { value: null; reason: string };
