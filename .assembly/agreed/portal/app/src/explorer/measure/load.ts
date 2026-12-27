/** What exists for a measure: its file blocks/<block>.json (EXPL-005, made by EXPL-002). */
export interface Area {
  /** The key of gold.dim_geography, for example "PL" or "TERC:12". */
  key: string;
  name_pl: string;
  name_en: string;
  /** "country", "voivodeship", "county", "commune". */
  level: string;
  /** The key of the voivodeship of a county or commune, else "". */
  parent: string;
}

export interface Block {
  measure: string;
  /** "" when the publisher gives none. */
  definition_pl: string;
  definition_en: string;
  publisher: string;
  /** The page of the publisher. */
  link: string;
  /** One sentence. */
  terms: string;
  /** The day on which its values were loaded, "2026-12-23". */
  loaded: string;
  areas: Area[];
  /** "2024", "2024-Q3", "2024-11"; the newest last. */
  periods: string[];
  /** name: key of the breakdown, "sex"; total: the member that stands for all, "" when there is none. */
  breakdowns: { name: string; name_pl: string; name_en: string; total: string; members: { key: string; name_pl: string; name_en: string }[] }[];
  /** For a member of a breakdown that does not have values in every period: "sex=M" to its first and last period. */
  limits: Record<string, [string, string]>;
  /** The measure keys of Gold whose rows are the values, each with the number the values are multiplied by, mostly 1. Of a
   * KPI those of its first publisher. */
  keys: Record<string, number>;
  /** breakdown_sk of Gold as text to its members: { "812": { "sex": "M" } }; {} for a row without a breakdown. */
  combinations: Record<string, Record<string, string>>;
  /** The data files of Gold that hold the values. */
  files: { key: string; bytes: number }[];
}

/** From GET /api/measures?block=<block>; asked once per visit. Throws when it cannot be read. */
export declare function loadBlock(block: string): Promise<Block>;
