/** Search and filters of the list of measures (EXPL-004). */
export interface Measure {
  id: string;
  /** The name in the language of the page; without an English name the Polish one with " (PL)". */
  name: string;
  /** True for a published KPI; these come first. */
  kpi: boolean;
  subject: string;
  publisher: string;
  /** "country", "voivodeship", "county", "commune". */
  areas: string[];
  /** "A", "Q", "M", "W", "D". */
  frequency: string;
  firstYear: number;
  lastYear: number;
}

export interface Filters {
  text?: string;
  subject?: string;
  publisher?: string;
  area?: string;
  frequency?: string;
  fromYear?: number;
  toYear?: number;
}

/** The measures that meet all filters, published KPIs first, then by name. */
export declare function filter(measures: Measure[], filters: Filters): Measure[];

/** The filters as the end of an address and back. */
export declare function toAddress(filters: Filters): string;
export declare function fromAddress(search: string): Filters;

/** One line of 06_published/portal/v1/measures.json as it is (.assembly/agreed/warehouse/explorer/measures_file.py). */
export interface Line extends Omit<Measure, "name"> {
  name_en: string;
  name_pl: string;
  unit: string;
  ways: ("sum" | "average" | "last")[];
  reason: string;
  public: boolean;
  table: string;
  keys: Record<string, { publisher: string; unit: string; checked: string }>;
  block: string;
}

/** All lines, from GET /api/measures; asked once per visit. Throws when they cannot be read. */
export declare function loadMeasures(): Promise<Line[]>;
