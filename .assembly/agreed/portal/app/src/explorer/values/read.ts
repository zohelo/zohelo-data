/** Reads values of Gold in the browser (EXPL-003, EXPL-016). */
export interface Choice {
  measure: string;
  areas: string[];
  /** "2024", "2024-Q3", "2024-11"; the newest last. */
  periods: string[];
  /** Name of a breakdown to its chosen members; a breakdown that is left out means its total. */
  breakdowns?: Record<string, string[]>;
}

export interface Value {
  area: string;
  period: string;
  breakdowns: Record<string, string>;
  value: number | null;
  /** "", "missing", "secret", "not applicable", "provisional" or "estimated". */
  code: string;
}

export declare function readValues(
  choice: Choice,
  more?: { signal?: AbortSignal; onProgress?: (share: number) => void }
): Promise<Value[]>;
