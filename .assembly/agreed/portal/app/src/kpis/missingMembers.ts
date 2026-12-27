/** What a total of a group says when members are missing (KPI-004). A secret value counts as missing. */
export type TotalAnswer =
  /** note is "" when nothing is missing, else "1 of 16 missing". */
  | { shown: true; note: string }
  /** For example "no total: 25 percent missing". More than 20 percent missing: no total. */
  | { shown: false; reason: string };

export declare function missingMembers(present: number, all: number): TotalAnswer;
