import type { StateCreator } from "zustand";
import {
  builtInWasmConnection,
  closeAllSessions,
  openSession,
  requireLocalDuckSession,
} from "@/services/engine";
import type { DuckStoreState, DuckdbSlice } from "../types";
import { getSetting } from "@/services/persistence/repositories/settingsRepository";
import { clampMaxResultRows, DEFAULT_MAX_RESULT_ROWS } from "./querySlice";
import { loadAppConfig } from "@/lib/appConfig";

export const DEFAULT_DUCKDB_MEMORY_LIMIT_MB = 4096;

export const createDuckdbSlice: StateCreator<
  DuckStoreState,
  [["zustand/devtools", never]],
  [],
  DuckdbSlice
> = (set, get) => ({
  db: null,
  connection: null,
  isInitialized: false,
  isLoading: false,
  error: null,
  currentDatabase: "memory",
  currentSession: null,

  initialize: async () => {
    console.info(`[DuckDB] crossOriginIsolated: ${self.crossOriginIsolated}`);
    // Load the build-time manifest first so kiosk UI flags are resolved before
    // the app renders (no flash of management panels on a locked-down deploy).
    await loadAppConfig();
    // The in-browser engine: queries, file import, deep links and parquet export all run on it.
    const session = await openSession(builtInWasmConnection());
    const { db, connection } = requireLocalDuckSession(session).local;

    set({
      db,
      connection,
      currentSession: session,
      isInitialized: true,
      currentDatabase: "memory",
    });

    // Engine tuning and extensions run on the shared connection. Each step is
    // best-effort: an offline browser still gets working basic SQL.
    const failedExtensions: string[] = [];

    try {
      await connection.query(`SET enable_http_metadata_cache=true`);
    } catch {
      console.warn("[DuckDB] Failed to set enable_http_metadata_cache");
    }

    const profileId = get().currentProfileId;

    try {
      let memoryLimitMb = DEFAULT_DUCKDB_MEMORY_LIMIT_MB;
      if (profileId) {
        const raw = await getSetting(profileId, "duckdb", "memory_limit_mb");
        if (raw) {
          const parsed = Number(JSON.parse(raw));
          if (Number.isFinite(parsed) && parsed >= 256 && parsed <= 16384) {
            memoryLimitMb = Math.floor(parsed);
          }
        }
      }
      await connection.query(`SET memory_limit='${memoryLimitMb}MB'`);
    } catch {
      console.warn("[DuckDB] Failed to set memory_limit");
    }

    // Result-row ceiling is enforced in JS by the engine layer, not by DuckDB,
    // so it only has to reach the store.
    try {
      let maxResultRows = DEFAULT_MAX_RESULT_ROWS;
      if (profileId) {
        const raw = await getSetting(profileId, "duckdb", "max_result_rows");
        if (raw) {
          const parsed = Number(JSON.parse(raw));
          if (Number.isFinite(parsed)) maxResultRows = clampMaxResultRows(parsed);
        }
      }
      set({ maxResultRows });
    } catch {
      console.warn("[DuckDB] Failed to read max_result_rows");
    }

    for (const ext of ["arrow", "parquet", "ducklake"]) {
      try {
        await connection.query(`INSTALL ${ext}`);
        if (ext === "ducklake") {
          await connection.query(`LOAD ${ext}`);
        }
      } catch {
        console.warn(`[DuckDB] Failed to install ${ext} extension`);
        failedExtensions.push(ext);
      }
    }

    await get().fetchDatabasesAndTablesInfo();

    // Load the lakehouse catalogue in the background (the Access session is the sign-in).
    setTimeout(() => {
      const state = get();
      if (state.portalAuth.token) {
        state.refreshLakehouseCatalog().catch((err) => {
          console.warn("[DuckDB] Auto-refresh lakehouse catalog failed:", err);
        });
      } else {
        state.signIn().catch((err) => {
          console.info("[DuckDB] Initial sign-in check deferred:", err);
        });
      }
    }, 100);
  },

  cleanup: async () => {
    try {
      await closeAllSessions();
    } finally {
      set({
        db: null,
        connection: null,
        currentSession: null,
        isInitialized: false,
        databases: [],
        currentDatabase: "memory",
        error: null,
        queryHistory: [],
        tabs: [
          {
            id: "home",
            title: "Home",
            type: "home",
            content: "",
          },
        ],
        activeTabId: "home",
      });
    }
  },
});
