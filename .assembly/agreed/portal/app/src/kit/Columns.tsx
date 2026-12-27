/** The table "Columns" of the page of the kit: one row per variable (KITS-003), with the way to the coarser period
 *  (KITS-004). It keeps nothing itself. */
import type { Column } from "./tidy";

export default function Columns(props: {
  columns: Column[];
  /** The period of the file, the coarsest one of all columns: "A", "S", "Q" or "M". */
  to: string;
  /** Share of cells without a value per column name, 0 to 1; left out while nothing is loaded. */
  missing?: Record<string, number>;
  onChange: (columns: Column[]) => void;
}): JSX.Element;
