/** How a kit file is cited (KITS-005). */
export interface Citation {
  /** Always "zohelo". */
  author: string;
  /** "Unemployment rate, Average wage and Live births, 16 voivodeships, 2016 to 2025". */
  title: string;
  /** The date of the data, the newest load date of the measures: "2026-12-23". */
  date: string;
  /** The same date as "2026.12.23". */
  version: string;
  /** The address of the page with the choice. */
  address: string;
}

export declare function citation(names: string[], areas: string, from: number, to: number, date: string, address: string): Citation;

/** citation.txt: "zohelo (2026). <title>. Version 2026.12.23, data of 23 Dec 2026. <address>" and an entry for BibTeX. */
export declare function text(citation: Citation): string;
