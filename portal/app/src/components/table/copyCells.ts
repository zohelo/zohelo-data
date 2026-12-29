/** Text for the clipboard that a Polish Excel reads right (PORT-010). */
export interface CopySettings {
  decimal: "," | ".";
  header: boolean;
}

const NEEDS_QUOTES = /[\t\n\r"]/;

/** A text with a tab, a line break or a quote stands in quotes, quotes doubled. */
function quoted(text: string): string {
  return NEEDS_QUOTES.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
}

/** Keeps a big integer as its digits in JSON, where JSON has no bigint. */
function bigintAsText(_key: string, inner: unknown): unknown {
  return typeof inner === "bigint" ? inner.toString() : inner;
}

/** The text of one value: a number with the chosen decimal sign, a date as the table shows it, an object as JSON. */
function cellText(value: unknown, decimal: string): string {
  if (value === null || value === undefined) return "";
  if (typeof value === "number") return String(value).replace(".", decimal);
  if (value instanceof Date) return value.toISOString().slice(0, 19).replace("T", " ");
  if (typeof value === "object") return JSON.stringify(value, bigintAsText);
  return String(value);
}

/** Rows joined by "\n" and cells by a tab. A text with a tab, a line break or a quote stands in quotes, quotes doubled. */
export function copyCells(_columns: string[], rows: unknown[][], settings: CopySettings): string {
  return rows.map((row) => row.map((value) => quoted(cellText(value, settings.decimal))).join("\t")).join("\n");
}
