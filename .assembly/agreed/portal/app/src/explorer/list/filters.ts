/** Search and filters of the list of measures (EXPL-004). */
export interface Measure {
  id: string;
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
