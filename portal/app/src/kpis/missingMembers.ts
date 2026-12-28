/** What a total of a group says when members are missing (KPI-004). A secret value counts as missing. */
export type TotalAnswer =
  /** note is "" when nothing is missing, else "1 of 16 missing". */
  | { shown: true; note: string }
  /** For example "no total: 25 percent missing". More than 20 percent missing: no total. */
  | { shown: false; reason: string };

/** Says the total of a group with `present` shown members out of `all`, or why there is no total. */
export function missingMembers(present: number, all: number): TotalAnswer {
  if (all === 0) return { shown: false, reason: "no total: no members" };
  const missing = all - present;
  if (missing === 0) return { shown: true, note: "" };
  const percent = Math.ceil((missing * 100) / all);
  if (percent > 20) return { shown: false, reason: `no total: ${percent} percent missing` };
  return { shown: true, note: `${missing} of ${all} missing` };
}
