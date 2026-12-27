/** The choice of the kit as an address (KITS-006). */
import type { Way } from "../explorer/table/totals";

export interface KitChoice {
  measures: { id: string; way?: Way }[];
  /** "voivodeship", as in Line.areas. */
  level: string;
  from: number;
  to: number;
  /** The date of the data that was saved last with this address: "2026-12-23"; "" before that. */
  data: string;
}

/** The end of the address, beginning with "?"; fromAddress(toAddress(x)) is x. */
export declare function toAddress(choice: KitChoice): string;

/** What an address says; a part that is missing or no sense is left out. */
export declare function fromAddress(search: string): Partial<KitChoice>;
