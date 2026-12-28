import { z } from "zod";
import type { DuckStoreState } from "@/store/types";
import { generateUUID } from "@/lib/utils";

/** The work behind the window "Import Data": checks a file of the computer, names its table and imports it. */

const ACCEPTED_TYPES = {
  "text/csv": [".csv"],
  "application/json": [".json"],
  "application/octet-stream": [".parquet", ".arrow", ".db", ".ddb"],
  "application/vnd.duckdb": [".duckdb", ".db", ".ddb"],
  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": [".xlsx"],
} as const;
/** What the window offers to choose. */
export const ACCEPTED_FILES = Object.values(ACCEPTED_TYPES).flat().join(",");

export const MAX_FILE_SIZE = 3 * 1024 * 1024 * 1024; // 3GB
const SUPPORTED_FILE_EXTENSIONS = [
  "csv",
  "json",
  "parquet",
  "arrow",
  "duckdb",
  "db",
  "ddb",
  "xlsx",
] as const;
export type ImportMode = "table" | "view";

export interface FileWithPreview extends File {
  preview?: string;
}

export interface UploadError {
  id: string;
  message: string;
  file?: string;
  severity: "error" | "warning";
}

export interface FileImportState {
  fileName: string;
  status: "pending" | "uploading" | "processing" | "success" | "error";
  progress?: number;
  error?: string;
}

// CSV import options
export interface CsvImportOptions {
  ignoreErrors: boolean;
  nullPadding: boolean;
  allVarchar: boolean;
  header: boolean;
  delimiter: string;
  autoDetect: boolean;
  // Advanced options
  quote?: string;
  escape?: string;
  skip?: number;
  nullStr?: string;
  dateFormat?: string;
  timestampFormat?: string;
  sampleSize?: number;
}

export const formatFileSize = (bytes: number): string => {
  if (bytes === 0) return "0 Bytes";
  const k = 1024;
  const sizes = ["Bytes", "KB", "MB", "GB"];
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  return `${parseFloat((bytes / Math.pow(k, i)).toFixed(2))} ${sizes[i]}`;
};

export const getErrorSuggestion = (errorMessage: string): string | null => {
  const lowerError = errorMessage.toLowerCase();

  // File format errors
  if (
    lowerError.includes("invalid") &&
    (lowerError.includes("csv") || lowerError.includes("json") || lowerError.includes("parquet"))
  ) {
    return "The file format may be corrupted or not match the expected structure. Try opening the file locally to verify its contents.";
  }

  // Parsing errors
  if (lowerError.includes("parse") || lowerError.includes("syntax")) {
    return "Data parsing failed. Consider adjusting CSV options like delimiter, quote character, or enabling 'ignore errors'.";
  }

  // Type detection errors
  if (lowerError.includes("type") || lowerError.includes("column")) {
    return "Column type detection failed. Try enabling 'auto-detect types' or manually specify column types in schema customization.";
  }

  // Memory/size errors
  if (lowerError.includes("memory") || lowerError.includes("out of")) {
    return "The file may be too large to process. Try importing a smaller file or use sampling options.";
  }

  // Table name errors
  if (lowerError.includes("table") && lowerError.includes("exist")) {
    return "A table with this name already exists. Choose a different name or the existing table will be replaced.";
  }

  return null;
};

const tableNameSchema = z
  .string()
  .trim()
  .min(1, "Table name cannot be empty")
  .regex(/^[a-zA-Z0-9_]+$/, "Table name can only contain letters, numbers, and underscores");

const DEFAULT_CSV_OPTIONS: CsvImportOptions = {
  ignoreErrors: true,
  nullPadding: true,
  allVarchar: false,
  header: true,
  delimiter: ",",
  autoDetect: true,
};

/** The ending of a file name in small letters. */
export const extensionOf = (fileName: string): string =>
  fileName.split(".").pop()?.toLowerCase() ?? "";

/** What is wrong with the name of a table; null when it can be used. */
export const tableNameFault = (name: string | undefined): string | null => {
  const checked = tableNameSchema.safeParse(name);
  return checked.success ? null : checked.error.issues[0].message;
};

/** The name of the table that a file gets when nobody gives another one. */
export const tableNameOf = (fileName: string): string =>
  fileName
    .replace(/\.[^/.]+$/, "")
    .replace(/[^a-zA-Z0-9_]/g, "_")
    .toLowerCase();

/** The options to begin with; only a CSV file has some. */
export const csvOptionsOf = (fileName: string): CsvImportOptions | undefined =>
  extensionOf(fileName) === "csv" ? { ...DEFAULT_CSV_OPTIONS } : undefined;

export const uploadError = (message: string, file?: string): UploadError => ({
  id: generateUUID(),
  file,
  message,
  severity: "error",
});

/** Why a file cannot be imported; empty when it can. */
export const validateFile = (file: File): UploadError[] => {
  const faults: UploadError[] = [];
  const extension = extensionOf(file.name);
  if (!SUPPORTED_FILE_EXTENSIONS.some((known) => known === extension)) {
    faults.push(uploadError(`Unsupported file type: .${extension}`, file.name));
  }
  if (file.size > MAX_FILE_SIZE) {
    faults.push(
      uploadError(`File exceeds maximum size of ${formatFileSize(MAX_FILE_SIZE)}`, file.name)
    );
  }
  return faults;
};

/** Reads a file of the computer and makes a table or a view of it. */
export const importLocalFile = async (
  importFile: DuckStoreState["importFile"],
  file: File,
  tableName: string,
  importMode: ImportMode,
  csv?: CsvImportOptions
): Promise<void> => {
  await importFile(
    file.name,
    await file.arrayBuffer(),
    tableName,
    extensionOf(file.name),
    undefined,
    csv ? { importMode, csv } : { importMode }
  );
};
