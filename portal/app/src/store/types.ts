import * as duckdb from "@duckdb/duckdb-wasm";
import type { DataSession } from "@/services/engine/types";
import type {
  PortalAuthState,
  LandingCatalogResolution,
  LakehouseLayer,
  ReleaseCatalogResolution,
} from "@/services/lakehouse/types";
import type {
  NativeLandingFile,
  NativeLandingFolder,
  NativeMetadataProgress,
} from "@/services/lakehouse/nativeLandingCatalog";

//
// Global Window type augmentation
//

declare global {
  interface Window {
    env?: {
      DUCK_UI_ALLOW_UNSIGNED_EXTENSIONS: boolean;
      DUCK_UI_DUCKDB_WASM_USE_CDN?: boolean;
      DUCK_UI_DUCKDB_WASM_BASE_URL?: string;
    };
  }
}

//
// Database & Table Types
//

export interface ColumnInfo {
  name: string;
  type: string;
  nullable: boolean;
}

export interface ColumnStats {
  column_name: string;
  column_type: string;
  min: string | null;
  max: string | null;
  approx_unique: string | null;
  avg: string | null;
  std: string | null;
  q25: string | null;
  q50: string | null;
  q75: string | null;
  count: string;
  null_percentage: string;
}

/**
 * Lazily-fetched value distribution for one column: an equi-width histogram
 * for numeric columns, the top values by count for everything else.
 */
export type ColumnDistribution =
  | { kind: "histogram"; bins: number[] }
  | { kind: "topk"; values: { value: string; count: number }[] };

export interface TableInfo {
  name: string;
  schema: string;
  /** Defaults to table for catalog sources that do not report a relation kind. */
  relationType?: "table" | "view";
  columns: ColumnInfo[];
  rowCount: number;
  createdAt: string;
  columnStats?: ColumnStats[];
}

export interface DatabaseInfo {
  name: string;
  tables: TableInfo[];
}

//
// Query Types
//

export interface QueryResult {
  columns: string[];
  columnTypes: string[];
  data: Record<string, unknown>[];
  rowCount: number;
  error?: string;
  /**
   * The engine stopped early at a row cap — `data` is a prefix of the real
   * result, not the whole thing. Consumers that export or aggregate MUST say
   * so rather than presenting a partial answer as complete.
   */
  truncated?: boolean;
  /** Engine execution time. Absent for results restored from persistence. */
  durationMs?: number;
}

export interface QueryHistoryItem {
  id: string;
  query: string;
  timestamp: Date;
  error?: string;
}

export interface ExternalQueryResponse {
  meta: Array<{ name: string; type: string }>;
  data: unknown[][];
  rows?: number;
}

//
// File System Types
//

export interface MountedFolderInfo {
  id: string;
  name: string;
  addedAt: Date;
  hasPermission: boolean;
}

//
// Editor & Chart Types
//

export type EditorTabType =
  "sql" | "home" | "settings" | "review" | "explorer";

export interface EditorTab {
  id: string;
  title: string;
  type: EditorTabType;
  content: string | { database?: string; table?: string };
  result?: QueryResult | null;
}

//
// Slice Interfaces
//

export interface DuckdbSlice {
  /**
   * DuckDB-WASM handles for the active session, when it runs in this tab.
   * Compatibility projection only — SQL execution and introspection go through
   * `currentSession`.
   */
  db: duckdb.AsyncDuckDB | null;
  connection: duckdb.AsyncDuckDBConnection | null;
  isInitialized: boolean;
  isLoading: boolean;
  error: string | null;
  currentDatabase: string;
  /**
   * Live session of the in-browser engine. Everything that executes SQL or reads
   * the catalog goes through this; `db`/`connection` above remain for the
   * DuckDB-WASM specific code paths (file import, parquet export).
   */
  currentSession: DataSession | null;

  initialize: () => Promise<void>;
  cleanup: () => Promise<void>;
}

/** Live view of a query that is still running. */
export interface QueryProgress {
  rows: number;
  batches: number;
  elapsedMs: number;
  /** Column headers, known from the engine before the first row arrives. */
  columns: string[];
}

export interface QuerySlice {
  queryHistory: QueryHistoryItem[];
  executingTabs: Record<string, boolean>;
  /** Per-tab progress for in-flight queries. Cleared when one settles. */
  queryProgress: Record<string, QueryProgress>;
  /**
   * Rows an editor query may return before the engine stops and marks the
   * result truncated. Guards the tab against a `SELECT *` on a huge table
   * materializing into JS objects and freezing it.
   */
  maxResultRows: number;
  setMaxResultRows: (rows: number) => void;

  executeQuery: (query: string, tabId?: string) => Promise<QueryResult | void>;
  /** Cancels the in-flight query started for this tab, if any. */
  cancelQuery: (tabId: string) => Promise<void>;
  clearHistory: () => void;
  exportParquet: (query: string) => Promise<Blob>;
}

export interface SchemaSlice {
  databases: DatabaseInfo[];
  isLoadingDbTablesFetch: boolean;
  schemaFetchError: string | null;

  fetchDatabasesAndTablesInfo: () => Promise<void>;
  fetchTableColumnStats: (
    databaseName: string,
    tableName: string,
    schema?: string
  ) => Promise<ColumnStats[]>;
  fetchColumnDistribution: (
    databaseName: string,
    tableName: string,
    columnName: string,
    columnType: string,
    schema?: string
  ) => Promise<ColumnDistribution | null>;
  deleteTable: (tableName: string, database?: string, schema?: string) => Promise<void>;
  importFile: (
    fileName: string,
    fileContent: ArrayBuffer,
    tableName: string,
    fileType: string,
    database?: string,
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    options?: Record<string, any>
  ) => Promise<void>;
}

export interface TabSlice {
  tabs: EditorTab[];
  activeTabId: string | null;

  createTab: (type?: EditorTabType, content?: string, title?: string) => string;
  closeTab: (tabId: string) => void;
  setActiveTab: (tabId: string) => void;
  updateTabQuery: (tabId: string, query: string) => void;
  updateTabTitle: (tabId: string, title: string) => void;
  moveTab: (oldIndex: number, newIndex: number) => void;
  closeAllTabs: () => void;

}

export interface FileSystemSlice {
  mountedFolders: MountedFolderInfo[];
  isFileSystemSupported: boolean;

  initFileSystem: () => Promise<void>;
  mountFolder: () => Promise<MountedFolderInfo | null>;
  unmountFolder: (id: string) => Promise<void>;
  refreshFolderPermissions: () => Promise<void>;
}

//
// Profile Types
//

export interface ProfileSlice {
  currentProfileId: string | null;
  isProfileLoaded: boolean;
  savedQueriesVersion: number;
  bumpSavedQueriesVersion: () => void;
  loadProfile: (profileId: string) => Promise<void>;
}

export interface LakehouseSlice {
  portalAuth: PortalAuthState;
  lakehouseCatalog: LakehouseLayer[];
  /** Pinned immutable release, or legacy when no pointer exists. */
  lakehouseRelease: ReleaseCatalogResolution | null;
  /** Independently pinned source Landing snapshots and source-specific metadata errors. */
  lakehouseLanding: LandingCatalogResolution | null;
  /** Physical native files, independent of published DuckDB datasets. */
  nativeLandingRoot: NativeLandingFolder | null;
  nativeLandingFolders: Record<string, NativeLandingFolder>;
  nativeLandingChildren: Record<
    string,
    { files: NativeLandingFile[]; loaded: boolean; loading: boolean; error: string | null }
  >;
  nativeLandingLoading: boolean;
  nativeLandingError: string | null;
  nativeLandingSelected: string | null;
  nativeLandingActionError: string | null;
  nativeMetadataTables: Record<string, string>;
  nativeMetadataLoading: string | null;
  nativeMetadataProgress: NativeMetadataProgress | null;
  nativeMetadataError: string | null;
  isLakehouseLoading: boolean;
  lakehouseStatusMessage: string;
  activeLakehouseDataset: string | null;
  activeLakehouseLayer: string | null;

  /** Re-checks the Cloudflare Access session (after an expired or refused API call). */
  signIn: () => Promise<boolean>;
  refreshLakehouseCatalog: () => Promise<void>;
  refreshNativeLanding: () => Promise<void>;
  loadNativeLandingFolder: (folderId: string) => Promise<void>;
  previewNativeLandingFile: (folderId: string, fileId: string) => Promise<string | null>;
  loadNativeMetadataTable: (folderId: string) => Promise<string | null>;
  cancelNativeMetadataScan: () => void;
  toggleLakehouseLayer: (layerName: string) => Promise<void>;
  toggleLakehouseTable: (layerName: string, tableName: string) => Promise<void>;
  selectLakehouseDataset: (layerName: string, tableName: string) => Promise<string | null>;
  selectLakehouseFile: (
    layerName: string,
    tableName: string,
    fileId: string
  ) => Promise<string | null>;
  /** Loads only the named tables from the pinned release and opens an unexecuted SQL tab. */
  prepareLakehouseQuery: (
    tables: ReadonlyArray<{ layerName: string; tableName: string }>,
    sql: string,
    title: string
  ) => Promise<string | null>;
  /** Loads only pinned-release tables referenced by SQL, before the normal engine run. */
  preparePublishedTablesForQuery: (sql: string) => Promise<void>;
}

//
// Composed Store Type
//

export type DuckStoreState = DuckdbSlice &
  QuerySlice &
  SchemaSlice &
  TabSlice &
  FileSystemSlice &
  ProfileSlice &
  LakehouseSlice;
