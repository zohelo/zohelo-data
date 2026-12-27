/** Text for the clipboard that a Polish Excel reads right (PORT-010). */
export interface CopySettings {
  decimal: "," | ".";
  header: boolean;
}

/** Rows joined by "\n" and cells by a tab. A text with a tab, a line break or a quote stands in quotes, quotes doubled. */
export declare function copyCells(columns: string[], rows: unknown[][], settings: CopySettings): string;
