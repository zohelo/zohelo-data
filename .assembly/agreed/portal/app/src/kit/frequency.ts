/** From months to years (KITS-004). Frequencies: "D", "M", "Q", "S" (half-year), "A"; weeks ("W") fit into nothing. */
import type { Line } from "../explorer/list/filters";
import type { Way } from "../explorer/table/totals";
import type { Value } from "../explorer/values/read";

/** The coarsest of the frequencies. */
export declare function coarsest(frequencies: string[]): string;

/** The ways of the rule of the measure (line.ways, the usual one first); [] when `from` does not fit into `to`. */
export declare function ways(line: Line, to: string): Way[];

/** "average of months", "sum of quarters", "last month". */
export declare function words(way: Way, from: string): string;

/** The values by the coarser period. With some values missing the result has the code "11 of 12 months"; with more than
 *  20 percent missing, or without the last one for the way "last", it is null with the code "missing". */
export declare function coarser(values: Value[], from: string, to: string, way: Way): Value[];
