/** What a result looks like as a file. The menus of the result table are made from ways(), their content from fileOf(). */
import { toast } from "sonner";
import type { CellObject } from "write-excel-file/browser";
import { fileSystemService } from "@/lib/fileSystem";
import { useDuckStore } from "@/store";
import { formatTimestampUTC } from "@/lib/datetime";

export type Format = "csv" | "json" | "xlsx" | "parquet";

export interface Way {
  format: Format;
  /** The entry of the menu: "Export as CSV", "Export as JSON", "Export as Excel (XLSX)", "Export as Parquet". */
  label: string;
  /** Why it is not offered. The menu shows the entry switched off with this text. */
  refused?: string;
}

type Rows = Record<string, unknown>[];

const TYPES: Record<Format, string> = {
  csv: "text/csv;charset=utf-8;",
  json: "application/json",
  xlsx: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
  parquet: "application/octet-stream",
};

const EXCEL_ROWS = 1_000_000;

/** The entries of the menu for a result with so many rows. */
export function ways(rowCount: number): Way[] {
  return [
    { format: "csv", label: "Export as CSV" },
    { format: "json", label: "Export as JSON" },
    {
      format: "xlsx",
      label: "Export as Excel (XLSX)",
      ...(rowCount > EXCEL_ROWS && {
        refused: "Excel holds at most 1,000,000 rows. Take CSV or Parquet.",
      }),
    },
    { format: "parquet", label: "Export as Parquet" },
  ];
}

/** The text of a value, as the table shows and copies it. Large numbers and dates included. */
export const textOf = (value: unknown): string => {
  if (value === null || value === undefined) return "null";
  if (typeof value === "bigint") return value.toString();
  if (value instanceof Date) return formatTimestampUTC(value);
  if (typeof value === "object") {
    try {
      return JSON.stringify(value, (_, v) => (typeof v === "bigint" ? v.toString() : v));
    } catch {
      return String(value);
    }
  }
  return String(value);
};

function csvOf(rows: Rows, columns: string[]): string {
  const cell = (value: unknown): string => {
    if (value === null || value === undefined) return "";
    if (typeof value === "string" && /[",\r\n]/.test(value))
      return `"${value.replace(/"/g, '""')}"`;
    if (typeof value === "object" || typeof value === "bigint")
      return `"${textOf(value).replace(/"/g, '""')}"`;
    return String(value);
  };
  return [columns, ...rows.map((row) => columns.map((column) => cell(row[column])))]
    .map((cells) => cells.join(","))
    .join("\n");
}

const jsonOf = (rows: Rows): string =>
  JSON.stringify(rows, (_, v) => (typeof v === "bigint" ? v.toString() : v), 2);

const MIDNIGHT = 24 * 60 * 60 * 1000;
const DAY_ONLY = "yyyy-mm-dd";
const WITH_TIME = "yyyy-mm-dd hh:mm:ss";

/** A cell of the sheet: dates and numbers stay what they are, a number that Excel cannot hold is a text. */
function cellOf(value: unknown, dates: string): CellObject | null {
  if (value === null || value === undefined) return null;
  if (value instanceof Date) return { value, type: Date, format: dates };
  if (typeof value === "boolean") return { value, type: Boolean };
  if (typeof value === "number" && Number.isFinite(value)) return { value, type: Number };
  if (typeof value === "bigint" && Number.isSafeInteger(Number(value)))
    return { value: Number(value), type: Number };
  return { value: textOf(value), type: String };
}

async function xlsxOf(rows: Rows): Promise<ArrayBuffer> {
  // Loaded only when it is needed.
  const { default: writeXlsxFile } = await import("write-excel-file/browser");
  const names = Object.keys(rows[0] ?? {});
  const dates = names.map((name) =>
    rows.every(({ [name]: v }) => !(v instanceof Date) || v.getTime() % MIDNIGHT === 0)
      ? DAY_ONLY
      : WITH_TIME
  );
  const widest = 50;
  const columns = names.map((name) => ({
    width: Math.min(
      widest,
      Math.max(name.length, ...rows.slice(0, 100).map((row) => String(row[name] || "").length))
    ),
  }));
  const head = names.map((value): CellObject => ({ value, type: String }));
  const body = rows.map((row) => names.map((name, at) => cellOf(row[name], dates[at])));
  return writeXlsxFile([head, ...body], { sheet: "Data", columns }).toArrayBuffer();
}

const sqlOf = (value: unknown): string => {
  if (value === null || value === undefined) return "NULL";
  if (typeof value === "string") return `'${value.replace(/'/g, "''")}'`;
  if (typeof value === "bigint") return value.toString();
  if (value instanceof Date) return `TIMESTAMP '${formatTimestampUTC(value)}'`;
  if (typeof value === "object") return `'${JSON.stringify(value).replace(/'/g, "''")}'`;
  return String(value);
};

async function parquetOf(rows: Rows): Promise<ArrayBuffer> {
  const { connection, db } = useDuckStore.getState();
  if (!connection || !db) throw new Error("Database not initialized");
  const keys = Object.keys(rows[0]);
  const values = rows.map((row) => `(${keys.map((key) => sqlOf(row[key])).join(", ")})`).join(", ");
  const names = keys.map((key) => `"${key}"`).join(", ");
  const file = `temp_export_${Date.now()}.parquet`;
  await connection.query(
    `COPY (SELECT * FROM (VALUES ${values}) AS t(${names})) TO '${file}' (FORMAT 'parquet')`
  );
  const buffer = await db.copyFileToBuffer(file);
  await db.dropFile(file);
  // A copy of its own: the engine may use the memory again.
  const content = new ArrayBuffer(buffer.byteLength);
  new Uint8Array(content).set(buffer);
  return content;
}

/** The content of the file. CSV holds the columns in `columns`, the others every column of the rows. */
export async function fileOf(format: Format, rows: Rows, columns: string[]): Promise<Blob> {
  const content =
    format === "csv"
      ? csvOf(rows, columns)
      : format === "json"
        ? jsonOf(rows)
        : await (format === "xlsx" ? xlsxOf(rows) : parquetOf(rows));
  return new Blob([content], { type: TYPES[format] });
}

const EXPORTED: Record<Format, string> = {
  csv: "Exported to CSV",
  json: "Exported to JSON",
  xlsx: "Exported to Excel",
  parquet: "Exported to Parquet (DuckDB format)",
};
const reason = (error: unknown) => (error instanceof Error ? error.message : "Unknown error");
const now = () => new Date().toISOString().slice(0, 19);

/** Gives a file to the browser to save. */
function download(content: Blob, name: string) {
  const url = URL.createObjectURL(content);
  const link = document.createElement("a");
  link.setAttribute("href", url);
  link.setAttribute("download", name);
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}

interface Result {
  rows: Rows;
  columns: string[];
}

/** Saves the result as a file of the browser and says so. */
export async function exportAs(format: Format, { rows, columns }: Result): Promise<void> {
  try {
    if (format === "parquet") toast.info("Preparing DuckDB export...");
    const name = format === "parquet" ? `export_${now()}` : `duck-ui-export-${now()}`;
    download(await fileOf(format, rows, columns), `${name}.${format}`);
    toast.success(EXPORTED[format]);
  } catch (error) {
    console.error("Export failed:", error);
    toast.error(
      format === "xlsx" ? "Failed to export to Excel" : `Failed to export: ${reason(error)}`
    );
  }
}

/** Saves the result into a mounted folder and says so. */
export async function saveTo(
  folder: { id: string; name: string },
  format: Format,
  { rows, columns }: Result
): Promise<void> {
  try {
    const fileName = `export-${now().replace(/:/g, "-")}.${format}`;
    const content = await fileOf(format, rows, columns);
    await fileSystemService.saveFile(folder.id, fileName, await content.arrayBuffer());
    toast.success(`Saved to ${folder.name}/${fileName}`);
  } catch (error) {
    console.error("Save to folder failed:", error);
    toast.error(`Failed to save: ${reason(error)}`);
  }
}
