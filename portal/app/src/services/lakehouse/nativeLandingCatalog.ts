/** Metadata-only browser for the actual retained 01_landing tree. */
import type * as duckdb from "@duckdb/duckdb-wasm";
import { runQuery, type LocalDuckSession } from "@/services/engine";
import { sqlEscapeIdentifier, sqlEscapeString } from "@/lib/sqlSanitize";
import { NATIVE_METADATA_COMMENT } from "@/lib/nativeMetadataOwnership";
import { fetchObjectBuffer } from "./api";
import { DownloadBudget, sha256Hex } from "./downloadLimit";
import { NATIVE_FOLDER_MIME, type NativeLandingFile, type NativeLandingFolder, type NativeMetadataRow, freshNativeFile, metadataColumns, metadataLiteral } from "./landingFolders";
export { NATIVE_FOLDER_MIME, type NativeLandingFile, type NativeLandingFolder, isNativeFolder, nativeMetadataNames, type NativeMetadataProgress, scanNativeSourceMetadata, resolveNativeLandingRoot, listNativeFolder } from "./landingFolders";

export const NATIVE_PREVIEW_LIMIT_BYTES = 8 * 1024 * 1024;

/** Publish the completed inventory atomically into this browser's local DuckDB session. */
export async function publishNativeMetadata(
  session: LocalDuckSession,
  tableName: string,
  rows: readonly NativeMetadataRow[],
  isCurrent: () => boolean
): Promise<string> {
  const target = `${sqlEscapeIdentifier("01_landing")}.${sqlEscapeIdentifier(tableName)}`;
  const staging = sqlEscapeIdentifier(`native_metadata_${crypto.randomUUID().replace(/-/g, "")}`);
  if (!isCurrent()) throw new Error("Landing metadata scan was superseded.");
  await runNativeDdl(session, `CREATE SCHEMA IF NOT EXISTS ${sqlEscapeIdentifier("01_landing")};`);
  await runNativeDdl(
    session,
    `CREATE TEMP TABLE ${staging} (
    file_id VARCHAR, source_folder_id VARCHAR, source_folder VARCHAR, relative_path VARCHAR,
    file_name VARCHAR, parent_folder_id VARCHAR, size_bytes BIGINT, mime_type VARCHAR,
    created_at_utc TIMESTAMP, modified_at_utc TIMESTAMP, metadata_refreshed_at_utc TIMESTAMP,
    sha256_checksum VARCHAR
  );`
  );
  try {
    for (let i = 0; i < rows.length; i += 100) {
      if (!isCurrent()) throw new Error("Landing metadata scan was superseded.");
      const values = rows
        .slice(i, i + 100)
        .map((row) => `(${metadataColumns.map((key) => metadataLiteral(row[key])).join(",")})`)
        .join(",");
      await runNativeDdl(session, `INSERT INTO ${staging} VALUES ${values};`);
    }
    if (!isCurrent()) throw new Error("Landing metadata scan was superseded.");
    await runNativeDdl(session, "BEGIN TRANSACTION;");
    try {
      if (!isCurrent()) throw new Error("Landing metadata scan was superseded.");
      await runNativeDdl(session, `CREATE OR REPLACE TABLE ${target} AS SELECT * FROM ${staging};`);
      await runNativeDdl(
        session,
        `COMMENT ON TABLE ${target} IS '${sqlEscapeString(NATIVE_METADATA_COMMENT)}';`
      );
      if (!isCurrent()) throw new Error("Landing metadata scan was superseded.");
      await runNativeDdl(session, "COMMIT;");
    } catch (error) {
      await runNativeDdl(session, "ROLLBACK;").catch(() => undefined);
      throw error;
    }
    return target;
  } finally {
    if (session.isOpen)
      await runNativeDdl(session, `DROP TABLE IF EXISTS ${staging};`).catch(() => undefined);
  }
}

type NativePreviewFormat = "csv" | "json" | "jsonl" | "parquet";

const activeNativePreviews = new WeakMap<
  object,
  { path: string; view: string; session: LocalDuckSession; unsubscribe: () => void }
>();

const activeNativeEngines = new Set<duckdb.AsyncDuckDB>();

const pendingNativeDisposals = new WeakMap<object, Promise<void>>();

const retireNativePreview = (db: duckdb.AsyncDuckDB) => {
  const active = activeNativePreviews.get(db);
  active?.unsubscribe();
  activeNativePreviews.delete(db);
  activeNativeEngines.delete(db);
};

const runNativeDdl = async (session: LocalDuckSession, sql: string) => {
  const result = await runQuery(session, sql);
  if (result.error) throw new Error(result.error);
};

function disposeNativePreview(db: duckdb.AsyncDuckDB): Promise<void> {
  const pending = pendingNativeDisposals.get(db);
  if (pending) return pending;
  const active = activeNativePreviews.get(db);
  if (!active) return Promise.resolve();
  // A closed local engine has discarded its TEMP namespace and registered
  // buffers. No SQL can be sent to it, and it must not block future browsing.
  if (!active.session.isOpen) {
    retireNativePreview(db);
    return Promise.resolve();
  }
  const task = (async () => {
    try {
      await runNativeDdl(
        active.session,
        `DROP VIEW IF EXISTS temp.${sqlEscapeIdentifier(active.view)};`
      );
      await db.dropFile(active.path);
      retireNativePreview(db);
    } catch (error) {
      // Closing an OPFS session destroys its temporary namespace and buffer.
      // A concurrent close can invalidate DDL already queued by refresh.
      if (!active.session.isOpen) {
        retireNativePreview(db);
        return;
      }
      throw error;
    } finally {
      pendingNativeDisposals.delete(db);
    }
  })();
  pendingNativeDisposals.set(db, task);
  return task;
}

export async function disposeAllNativePreviews(): Promise<void> {
  await Promise.all([...activeNativeEngines].map(disposeNativePreview));
}

export function nativePreviewFormat(file: NativeLandingFile): NativePreviewFormat | null {
  if (
    file.mimeType === NATIVE_FOLDER_MIME ||
    file.capabilities?.canDownload !== true ||
    !file.size ||
    file.size > NATIVE_PREVIEW_LIMIT_BYTES ||
    !file.version ||
    !file.modifiedTime ||
    !Number.isFinite(Date.parse(file.modifiedTime)) ||
    !/^[a-fA-F0-9]{64}$/.test(file.sha256Checksum ?? "")
  )
    return null;
  const parts = file.name.toLowerCase().split(".");
  const suffix = parts[parts.length - 1];
  if (suffix === "csv" || suffix === "json" || suffix === "jsonl" || suffix === "parquet")
    return suffix;
  return null;
}

/** Verify native bytes before creating a temporary, non-publication SQL view. */
export async function previewNativeFile(
  session: LocalDuckSession,
  selected: NativeLandingFile,
  folders: Readonly<Record<string, NativeLandingFolder>>,
  rootId: string,
  token: string,
  isCurrent: () => boolean,
  budget: DownloadBudget
): Promise<string> {
  const db = session.local.db;
  if (!session.isOpen || typeof session.onClose !== "function")
    throw new Error("Native Landing preview needs an open local session.");
  const before = await freshNativeFile(selected, folders, rootId, token, isCurrent);
  const format = nativePreviewFormat(before);
  if (!format)
    throw new Error(
      "Preview requires a supported file of at most 8 MiB with a verifiable SHA-256. Open it from R2 instead."
    );
  budget.reserve(before.size!, before.name);
  const bytes = await fetchObjectBuffer(before.id, token, NATIVE_PREVIEW_LIMIT_BYTES);
  if (!isCurrent()) throw new Error("Native Landing preview was superseded.");
  budget.consume(bytes.byteLength, before.name);
  if (
    bytes.byteLength !== before.size ||
    (await sha256Hex(bytes)).toLowerCase() !== before.sha256Checksum!.toLowerCase()
  ) {
    throw new Error("Native Landing bytes do not match the R2 index metadata.");
  }
  const after = await freshNativeFile(selected, folders, rootId, token, isCurrent);
  if (
    after.version !== before.version ||
    after.modifiedTime !== before.modifiedTime ||
    after.size !== before.size ||
    after.sha256Checksum !== before.sha256Checksum
  ) {
    throw new Error("Native Landing file changed during preview.");
  }
  const view = `native_preview_${crypto.randomUUID().replace(/-/g, "")}`;
  const path = `/native-preview/${encodeURIComponent(before.id)}/${before.sha256Checksum}/${encodeURIComponent(before.version!)}/${view}/${encodeURIComponent(before.name)}`;
  await disposeNativePreview(db);
  if (!isCurrent()) throw new Error("Native Landing preview was superseded.");
  await db.registerFileBuffer(path, bytes);
  const reader =
    format === "parquet"
      ? "read_parquet"
      : format === "csv"
        ? "read_csv_auto"
        : format === "jsonl"
          ? "read_ndjson_auto"
          : "read_json_auto";
  const target = `temp.${sqlEscapeIdentifier(view)}`;
  try {
    await runNativeDdl(
      session,
      `CREATE TEMP VIEW ${sqlEscapeIdentifier(view)} AS SELECT * FROM ${reader}('${sqlEscapeString(path)}');`
    );
  } catch (error) {
    // A failed streamed DDL result can still have created the TEMP view.
    if (session.isOpen)
      await runNativeDdl(session, `DROP VIEW IF EXISTS ${target};`).catch(() => undefined);
    await db.dropFile(path).catch(() => undefined);
    throw error;
  }
  if (!isCurrent()) {
    if (session.isOpen)
      await runNativeDdl(session, `DROP VIEW IF EXISTS ${target};`).catch(() => undefined);
    if (session.isOpen) await db.dropFile(path).catch(() => undefined);
    throw new Error("Native Landing preview was superseded.");
  }
  const unsubscribe = session.onClose(() => {
    if (activeNativePreviews.get(db)?.view === view) retireNativePreview(db);
  });
  if (!session.isOpen) throw new Error("Native Landing preview session closed.");
  activeNativePreviews.set(db, { path, view, session, unsubscribe });
  activeNativeEngines.add(db);
  return target;
}
