/** What a result looks like as a file. The menus of the result table are made from ways(), their content from fileOf(). */
import { toast } from "sonner";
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

/** The entries of the menu for a result with so many rows. Nothing is refused yet. */
export function ways(_rowCount: number): Way[] {
  return [
    { format: "csv", label: "Export as CSV" },
    { format: "json", label: "Export as JSON" },
    { format: "xlsx", label: "Export as Excel (XLSX)" },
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
    if (typeof value === "string" && value.includes(",")) return `"${value.replace(/"/g, '""')}"`;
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

async function xlsxOf(rows: Rows): Promise<ArrayBuffer> {
  // Loaded only when it is needed: the library is large.
  const ExcelJS = await import("exceljs");
  const plain = rows.map((row) =>
    Object.fromEntries(
      Object.entries(row).map(([key, v]) => [key, typeof v === "bigint" ? v.toString() : v])
    )
  );
  const workbook = new ExcelJS.Workbook();
  const worksheet = workbook.addWorksheet("Data");
  const maxWidth = 50;
  worksheet.columns = Object.keys(plain[0] || {}).map((key) => ({
    header: key,
    key,
    width: Math.min(
      maxWidth,
      Math.max(key.length, ...plain.slice(0, 100).map((row) => String(row[key] || "").length))
    ),
  }));
  worksheet.addRows(plain);
  return (await workbook.xlsx.writeBuffer()) as ArrayBuffer;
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
