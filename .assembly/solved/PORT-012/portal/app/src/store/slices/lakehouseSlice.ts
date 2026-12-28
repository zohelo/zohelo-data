import type { StateCreator } from "zustand";
import { toast } from "sonner";
import { asLocalDuckSession } from "@/services/engine";
import { sqlEscapeIdentifier } from "@/lib/sqlSanitize";
import { listOwnedNativeMetadataTables } from "@/lib/nativeMetadataOwnership";
import {
  clearStoredTokenIfCurrent,
  createDownloadBudget,
  getStoredToken,
  loadFileIntoDuckDB,
  loadTableIntoDuckDB,
  loadTablesIntoDuckDB,
  requestAccessSession,
  resolvePublishedTableReferences,
  resolveNativeLandingRoot,
  listNativeFolder,
  isNativeFolder,
  previewNativeFile,
  disposeAllNativePreviews,
  nativeMetadataNames,
  scanNativeSourceMetadata,
  publishNativeMetadata,
  isPortalAuthError,
  type LakehouseTable,
  type PublishedDataset,
} from "@/services/lakehouse";
import type { DuckStoreState, LakehouseSlice } from "../types";
import { emptyTree, loadLayer, loadTableFiles, reloadTree } from "./lakehouseTree";

const messageOf = (error: unknown) => (error instanceof Error ? error.message : "Unknown error");

const clearSignInAfterAuthFailure = (
  set: (state: Partial<DuckStoreState>) => void,
  get: () => DuckStoreState,
  token: string,
  error: unknown
): boolean => {
  if (!isPortalAuthError(error) || get().portalAuth.token !== token) return false;
  clearStoredTokenIfCurrent(token);
  void disposeAllNativePreviews().catch(() => {
    set({
      lakehouseStatusMessage:
        "Could not remove a local native preview. Start a fresh DuckDB session.",
    });
  });
  set({
    portalAuth: { token: null, isAuthenticated: false, authSource: "none", error: error.message },
    lakehouseStatusMessage: "Portal authorization expired or was denied. Sign in again.",
    nativeLandingRoot: null,
    nativeLandingFolders: {},
    nativeLandingChildren: {},
    nativeLandingSelected: null,
    nativeLandingActionError: null,
    nativeMetadataTables: {},
    nativeMetadataLoading: null,
    nativeMetadataError: null,
    nativeLandingError: error.message,
    nativeLandingLoading: false,
  });
  return true;
};

export const createLakehouseSlice: StateCreator<
  DuckStoreState,
  [["zustand/devtools", never]],
  [],
  LakehouseSlice
> = (set, get) => {
  let refreshGeneration = 0;
  let nativeGeneration = 0;
  let nativeMetadataSequence = 0;
  let nativeMetadataAbort: AbortController | null = null;
  const abortMetadataScan = () => {
    nativeMetadataSequence += 1;
    nativeMetadataAbort?.abort();
    nativeMetadataAbort = null;
  };
  let nativeActionSequence = 0;
  let busy = false;
  const downloadBudgets = new WeakMap<object, ReturnType<typeof createDownloadBudget>>();
  const metadataRelations = new WeakMap<object, Set<string>>();
  let metadataInFlight: Promise<unknown> | null = null;
  let metadataCleanup: Promise<void> | null = null;
  let metadataCleanupDb: object | null = null;
  const clearMetadataRelations = async (session = get().currentSession) => {
    const local = asLocalDuckSession(session)?.local;
    if (!local) return;
    const names = metadataRelations.get(local.db);
    if (!names) return;
    const owned = new Set(await listOwnedNativeMetadataTables(local.connection));
    for (const name of [...names]) {
      if (!session?.isOpen) {
        names.clear();
        break;
      }
      if (owned.has(name))
        await local.connection.query(
          `DROP TABLE IF EXISTS ${sqlEscapeIdentifier("01_landing")}.${sqlEscapeIdentifier(name)};`
        );
      names.delete(name);
    }
    if (names.size === 0) metadataRelations.delete(local.db);
  };
  const beginMetadataCleanup = (session = get().currentSession): Promise<void> => {
    const previous = metadataCleanup;
    metadataCleanupDb = asLocalDuckSession(session)?.local.db ?? null;
    const task = (async () => {
      await previous?.catch(() => undefined);
      await metadataInFlight?.catch(() => undefined);
      await clearMetadataRelations(session);
    })();
    metadataCleanup = task;
    return task;
  };
  const handleAuthFailure = (token: string, error: unknown): boolean => {
    const session = get().currentSession;
    const handled = clearSignInAfterAuthFailure(set, get, token, error);
    if (handled) {
      nativeGeneration += 1;
      abortMetadataScan();
      set({ nativeMetadataLoading: null, nativeMetadataProgress: null });
      void beginMetadataCleanup(session).catch(() =>
        set({
          lakehouseStatusMessage:
            "Could not remove local Landing metadata tables. Start a fresh DuckDB session.",
        })
      );
    }
    return handled;
  };
  const loadMetadataUntracked = async (folderId: string): Promise<string | null> => {
    if (get().nativeMetadataLoading)
      throw new Error("A Landing source metadata scan is already running.");
    const token = get().portalAuth.token;
    const root = get().nativeLandingRoot;
    const folder = get().nativeLandingFolders[folderId];
    const tableName = get().nativeMetadataTables[folderId];
    const session = asLocalDuckSession(get().currentSession);
    const local = session?.local;
    const generation = nativeGeneration;
    const sequence = nativeMetadataSequence;
    if (!token || !root || !folder || !tableName || !local || !session) {
      set({
        nativeMetadataError:
          "Sign in, load Landing source folders, and start a local DuckDB session.",
      });
      return null;
    }
    const current = () =>
      generation === nativeGeneration &&
      sequence === nativeMetadataSequence &&
      get().portalAuth.token === token &&
      get().nativeLandingRoot === root &&
      get().currentSession === session;
    const names = metadataRelations.get(local.db);
    if (names?.has(tableName)) {
      const owned = await listOwnedNativeMetadataTables(local.connection);
      if (owned.includes(tableName) && current())
        return `${sqlEscapeIdentifier("01_landing")}.${sqlEscapeIdentifier(tableName)}`;
      names.delete(tableName);
    }
    const controller = new AbortController();
    nativeMetadataAbort = controller;
    set({
      nativeMetadataLoading: folderId,
      nativeMetadataProgress: null,
      nativeMetadataError: null,
    });
    let folderCount = 1;
    let listPages = 0;
    try {
      const rows = await scanNativeSourceMetadata(
        folder,
        root,
        token,
        current,
        (progress) => {
          if (current()) {
            folderCount = progress.folders;
            listPages = progress.listPages;
            set({ nativeMetadataProgress: progress });
          }
        },
        controller.signal
      );
      if (!current()) return null;
      // Never replace an unrelated user/release relation with the same name.
      const existing = await local.connection.query(
        `SELECT table_name FROM information_schema.tables WHERE table_schema = '01_landing' AND lower(table_name) = lower('${tableName.replace(/'/g, "''")}')`
      );
      if (
        existing.toArray().length &&
        !(await listOwnedNativeMetadataTables(local.connection)).includes(tableName)
      )
        throw new Error(
          `Local relation '${tableName}' already exists. Start a fresh DuckDB session to load this metadata table.`
        );
      const target = await publishNativeMetadata(session, tableName, rows, current);
      const registered = metadataRelations.get(local.db) ?? new Set<string>();
      registered.add(tableName);
      metadataRelations.set(local.db, registered);
      if (!current()) return null;
      if (current())
        set({
          lakehouseStatusMessage: `Scanned ${rows.length} original file(s) across ${folderCount} folders (${listPages} R2 index pages) for ${folder.name}. Query ${target}.`,
        });
      return current() ? target : null;
    } catch (error) {
      if (current()) {
        if (!handleAuthFailure(token, error)) set({ nativeMetadataError: messageOf(error) });
      }
      return null;
    } finally {
      if (nativeMetadataAbort === controller) nativeMetadataAbort = null;
      if (current()) set({ nativeMetadataLoading: null, nativeMetadataProgress: null });
      else if (
        generation === nativeGeneration &&
        get().nativeMetadataLoading === folderId &&
        nativeMetadataAbort === null
      )
        set({ nativeMetadataLoading: null, nativeMetadataProgress: null });
    }
  };
  const loadMetadata = (folderId: string): Promise<string | null> => {
    if (metadataInFlight)
      return Promise.reject(new Error("A Landing source metadata scan is already running."));
    const task = loadMetadataUntracked(folderId);
    metadataInFlight = task;
    void task
      .finally(() => {
        if (metadataInFlight === task) metadataInFlight = null;
      })
      .catch(() => undefined);
    return task;
  };
  const budgetForEngine = (db: object) => {
    let budget = downloadBudgets.get(db);
    if (!budget) {
      budget = createDownloadBudget();
      downloadBudgets.set(db, budget);
    }
    return budget;
  };
  const select = async (
    layerName: string,
    tableName: string,
    fileId?: string
  ): Promise<string | null> => {
    if (busy) return null;
    const session = get().currentSession;
    const local = asLocalDuckSession(session)?.local;
    const token = get().portalAuth.token;
    const table = get()
      .lakehouseCatalog.find((layer) => layer.name === layerName)
      ?.children.find((item) => item.name === tableName);
    const file =
      fileId === undefined ? undefined : table?.children.find((item) => item.id === fileId);
    const label = file?.name ?? tableName;
    const current = () => get().currentSession === session && get().portalAuth.token === token;
    if (!local) {
      set({
        lakehouseStatusMessage:
          "DuckDB is still initializing. Please wait, then select the dataset again.",
      });
      return null;
    }
    busy = true;
    set({
      isLakehouseLoading: true,
      lakehouseStatusMessage: `Loading '${label}' from R2...`,
    });
    try {
      if (!table) throw new Error(`Dataset '${tableName}' was not found in the catalog.`);
      let queryTarget: string;
      if (fileId !== undefined) {
        if (!file) throw new Error("The requested file was not found in the catalog.");
        ({ queryTarget } = await loadFileIntoDuckDB(
          local.db,
          local.connection,
          tableName,
          file,
          token ?? "",
          budgetForEngine(local.db),
          async () => {
            if (!current())
              throw new Error("Portal session changed before file preview could be published.");
          }
        ));
      } else {
        ({ queryTarget } = await loadTableIntoDuckDB(
          local.db,
          local.connection,
          tableName,
          table.id,
          table.children,
          token ?? "",
          layerName,
          budgetForEngine(local.db)
        ));
      }
      if (!current()) return null;
      let schemaWarning = "";
      try {
        await get().fetchDatabasesAndTablesInfo();
      } catch (error) {
        schemaWarning = ` Schema refresh failed: ${messageOf(error)}`;
      }
      if (!current()) return null;
      set({
        activeLakehouseDataset: tableName,
        activeLakehouseLayer: layerName,
        lakehouseStatusMessage: `Loaded '${label}'. Query ${queryTarget}.${schemaWarning}`,
      });
      toast.success(`Loaded '${label}'`);
      return queryTarget;
    } catch (error) {
      const authFailure = handleAuthFailure(token ?? "", error);
      if (current()) {
        const message = authFailure
          ? "Portal authorization expired or was denied. Sign in again."
          : `Error loading '${label}': ${messageOf(error)}`;
        set({ lakehouseStatusMessage: message });
        toast.error(message);
      }
      return null;
    } finally {
      busy = false;
      set({ isLakehouseLoading: false });
    }
  };

  const prepareLakehouseQuery = async (
    requestedTables: ReadonlyArray<{ layerName: string; tableName: string }>,
    sql: string,
    title: string
  ): Promise<string | null> => {
    if (busy) return null;
    const session = get().currentSession;
    const local = asLocalDuckSession(session)?.local;
    const token = get().portalAuth.token;
    const current = () => get().currentSession === session && get().portalAuth.token === token;
    if (!local) {
      set({
        lakehouseStatusMessage:
          "DuckDB is still initializing. Please wait, then open the join example again.",
      });
      return null;
    }
    if (!token) {
      set({ lakehouseStatusMessage: "Sign in before preparing a SQL query." });
      return null;
    }
    if (!sql.trim() || !title.trim() || requestedTables.length === 0) {
      set({
        lakehouseStatusMessage:
          "The join example must include SQL, a title, and at least one dataset.",
      });
      return null;
    }

    let selections: Array<{
      datasetName: string;
      tableFolderId: string | null;
      files: LakehouseTable["children"];
      layerName: string;
    }>;
    try {
      selections = requestedTables.map(({ layerName, tableName }) => {
        const table = get()
          .lakehouseCatalog.find((layer) => layer.name === layerName)
          ?.children.find((item) => item.name === tableName);
        if (!table) {
          throw new Error(`Dataset '${layerName}.${tableName}' was not found in the lakehouse.`);
        }
        return {
          datasetName: table.name,
          tableFolderId: table.id,
          files: table.children,
          layerName: table.layer,
        };
      });
    } catch (error) {
      set({ lakehouseStatusMessage: `Error preparing SQL query: ${messageOf(error)}` });
      return null;
    }
    const label = selections.map((table) => table.datasetName).join(", ");
    busy = true;
    set({
      isLakehouseLoading: true,
      lakehouseStatusMessage: `Loading ${selections.length} selected dataset(s) from R2...`,
    });
    try {
      await loadTablesIntoDuckDB(
        local.db,
        local.connection,
        selections,
        token,
        budgetForEngine(local.db),
        async () => {
          if (!current()) {
            throw new Error("The sign-in changed before the selected tables could be prepared.");
          }
        }
      );
      if (!current()) return null;
      let schemaWarning = "";
      try {
        await get().fetchDatabasesAndTablesInfo();
      } catch (error) {
        schemaWarning = ` Schema refresh failed: ${messageOf(error)}`;
      }
      if (!current()) return null;
      const tabId = get().createTab("sql", sql, title);
      const lastSelection = selections[selections.length - 1];
      set({
        activeLakehouseDataset: lastSelection?.datasetName ?? null,
        activeLakehouseLayer: lastSelection?.layerName ?? null,
        lakehouseStatusMessage: `Loaded ${selections.length} dataset(s): ${label}. SQL is ready to run.${schemaWarning}`,
      });
      toast.success("Join SQL is ready to run");
      return tabId;
    } catch (error) {
      const authFailure = handleAuthFailure(token, error);
      if (current()) {
        const message = authFailure
          ? "Portal authorization expired or was denied. Sign in again."
          : `Error preparing SQL query: ${messageOf(error)}`;
        set({ lakehouseStatusMessage: message });
        toast.error(message);
      }
      return null;
    } finally {
      busy = false;
      set({ isLakehouseLoading: false });
    }
  };

  /**
   * Scans the original files of the sources whose table of metadata a SQL statement names.
   * This runs before the engine execution begins; it never opens a tab or submits the
   * statement itself. Remote engines and ordinary local SQL go on unchanged.
   */
  const preparePublishedTablesForQuery = async (sql: string): Promise<void> => {
    const session = get().currentSession;
    const local = asLocalDuckSession(session)?.local;
    if (local && metadataCleanupDb === local.db) await metadataCleanup;
    const token = get().portalAuth.token;
    const metadataGeneration = nativeGeneration;
    const metadataRoot = get().nativeLandingRoot;
    const metadataNames = new Map(
      Object.entries(get().nativeMetadataTables).map(([id, table]) => [table, id])
    );
    const datasets: PublishedDataset[] = [...metadataNames.keys()].map((table) => ({
      dataset_id: table,
      layer: "01_landing",
      table_name: table,
      columns: [],
      files: [],
    }));
    if (!local || datasets.length === 0) return;
    const current = () => get().currentSession === session && get().portalAuth.token === token;
    try {
      const referenced = await resolvePublishedTableReferences(local.connection, sql, datasets);
      if (
        !current() ||
        metadataGeneration !== nativeGeneration ||
        get().nativeLandingRoot !== metadataRoot
      )
        throw new Error("The sign-in changed before SQL dependencies could be resolved.");
      for (const table of referenced) {
        const target = await loadMetadata(metadataNames.get(table.datasetName)!);
        if (!target)
          throw new Error(get().nativeMetadataError ?? "Landing metadata scan was superseded.");
      }
    } catch (error) {
      const authFailure = token ? handleAuthFailure(token, error) : false;
      if (current())
        set({
          lakehouseStatusMessage: authFailure
            ? "Portal authorization expired or was denied. Sign in again."
            : `Could not load published query data: ${messageOf(error)}`,
        });
      throw error;
    }
  };

  const token = getStoredToken();
  return {
    portalAuth: {
      token,
      isAuthenticated: !!token,
      authSource: token ? "access" : "none",
      error: null,
    },
    lakehouseCatalog: emptyTree(),
    // No release is pinned any more; both stay empty until the last reader of them is gone.
    lakehouseRelease: null,
    lakehouseLanding: null,
    nativeLandingRoot: null,
    nativeLandingFolders: {},
    nativeLandingChildren: {},
    nativeLandingLoading: false,
    nativeLandingError: null,
    nativeLandingSelected: null,
    nativeLandingActionError: null,
    nativeMetadataTables: {},
    nativeMetadataLoading: null,
    nativeMetadataProgress: null,
    nativeMetadataError: null,
    isLakehouseLoading: false,
    lakehouseStatusMessage: "Sign in to browse the R2 lakehouse.",
    activeLakehouseDataset: null,
    activeLakehouseLayer: null,

    signIn: async () => {
      try {
        set({
          isLakehouseLoading: true,
          lakehouseStatusMessage: "Checking the sign-in…",
        });
        const nextToken = await requestAccessSession();
        nativeGeneration += 1;
        abortMetadataScan();
        set({
          portalAuth: {
            token: nextToken,
            isAuthenticated: true,
            authSource: "access",
            error: null,
          },
        });
        await get().refreshLakehouseCatalog();
        return true;
      } catch (error) {
        const message = messageOf(error);
        set({ lakehouseStatusMessage: `Sign-in error: ${message}` });
        toast.error(message);
        return false;
      } finally {
        set({ isLakehouseLoading: false });
      }
    },

    refreshNativeLanding: async () => {
      const token = get().portalAuth.token;
      const generation = ++nativeGeneration;
      abortMetadataScan();
      nativeActionSequence += 1;
      const oldSession = get().currentSession;
      set({
        nativeLandingRoot: null,
        nativeLandingFolders: {},
        nativeLandingChildren: {},
        nativeLandingSelected: null,
        nativeLandingActionError: null,
        nativeLandingError: null,
        nativeLandingLoading: !!token,
        nativeMetadataTables: {},
        nativeMetadataLoading: null,
        nativeMetadataProgress: null,
        nativeMetadataError: null,
      });
      try {
        await beginMetadataCleanup(oldSession);
      } catch (error) {
        if (generation === nativeGeneration)
          set({
            nativeMetadataError: `Could not remove old metadata tables; start a fresh DuckDB session: ${messageOf(error)}`,
            nativeLandingLoading: false,
          });
        return;
      }
      if (!token) return;
      const current = () => generation === nativeGeneration && get().portalAuth.token === token;
      try {
        await disposeAllNativePreviews();
        if (!current()) return;
        const root = await resolveNativeLandingRoot(token);
        if (!current()) return;
        set({
          nativeLandingRoot: root,
          nativeLandingFolders: { [root.id]: root },
          nativeLandingLoading: false,
        });
        await get().loadNativeLandingFolder(root.id);
      } catch (error) {
        if (!current()) return;
        handleAuthFailure(token, error);
        if (current()) set({ nativeLandingError: messageOf(error), nativeLandingLoading: false });
      }
    },

    loadNativeLandingFolder: async (folderId) => {
      const token = get().portalAuth.token;
      const root = get().nativeLandingRoot;
      const folders = get().nativeLandingFolders;
      const folder = folders[folderId];
      const generation = nativeGeneration;
      if (!token || !root || !folder || get().nativeLandingChildren[folderId]?.loading) return;
      const current = () =>
        generation === nativeGeneration &&
        get().portalAuth.token === token &&
        get().nativeLandingRoot === root;
      set({
        nativeLandingChildren: {
          ...get().nativeLandingChildren,
          [folderId]: { files: [], loaded: false, loading: true, error: null },
        },
      });
      try {
        const files = await listNativeFolder(folder, folders, root.id, token, current);
        if (!current()) return;
        const newFolders = { ...get().nativeLandingFolders };
        for (const file of files) {
          if (isNativeFolder(file)) newFolders[file.id] = file;
        }
        set({
          nativeLandingFolders: newFolders,
          nativeLandingChildren: {
            ...get().nativeLandingChildren,
            [folderId]: { files, loaded: true, loading: false, error: null },
          },
          ...(folderId === root.id
            ? {
                nativeMetadataTables: Object.fromEntries(
                  nativeMetadataNames(files.filter(isNativeFolder)).entries()
                ),
              }
            : {}),
        });
      } catch (error) {
        if (!current()) return;
        handleAuthFailure(token, error);
        if (current())
          set({
            nativeLandingChildren: {
              ...get().nativeLandingChildren,
              [folderId]: { files: [], loaded: false, loading: false, error: messageOf(error) },
            },
          });
      }
    },

    previewNativeLandingFile: async (folderId, fileId) => {
      const sequence = ++nativeActionSequence;
      const token = get().portalAuth.token;
      const root = get().nativeLandingRoot;
      const selected = get().nativeLandingChildren[folderId]?.files.find(
        (file) => file.id === fileId
      );
      const session = get().currentSession;
      const localSession = asLocalDuckSession(session);
      const local = localSession?.local;
      const generation = nativeGeneration;
      if (!token || !root || !selected || !localSession || !local) {
        set({
          nativeLandingActionError:
            "Sign in and start a local DuckDB session to preview this file.",
        });
        return null;
      }
      const current = () =>
        generation === nativeGeneration &&
        sequence === nativeActionSequence &&
        get().portalAuth.token === token &&
        get().nativeLandingRoot === root &&
        get().currentSession === session;
      set({ nativeLandingSelected: fileId, nativeLandingActionError: null });
      try {
        const target = await previewNativeFile(
          localSession,
          selected,
          get().nativeLandingFolders,
          root.id,
          token,
          current,
          budgetForEngine(local.db)
        );
        if (!current()) return null;
        await get().fetchDatabasesAndTablesInfo();
        return current() ? target : null;
      } catch (error) {
        if (!current()) return null;
        handleAuthFailure(token, error);
        if (current()) set({ nativeLandingActionError: messageOf(error) });
        return null;
      }
    },

    loadNativeMetadataTable: async (folderId) => {
      if (get().nativeMetadataLoading) return null;
      return loadMetadata(folderId);
    },
    cancelNativeMetadataScan: () => {
      if (
        !get().nativeMetadataLoading ||
        !nativeMetadataAbort ||
        get().nativeMetadataProgress?.phase === "cancelling"
      )
        return;
      abortMetadataScan();
      set({
        nativeMetadataProgress: {
          phase: "cancelling",
          folders: get().nativeMetadataProgress?.folders ?? 0,
          files: get().nativeMetadataProgress?.files ?? 0,
          listPages: get().nativeMetadataProgress?.listPages ?? 0,
          startedAtMs: get().nativeMetadataProgress?.startedAtMs ?? Date.now(),
        },
        nativeMetadataError: "Landing metadata scan cancelled.",
      });
    },

    refreshLakehouseCatalog: async () => {
      if (get().portalAuth.token) void get().refreshNativeLanding();
      if (busy) return;
      const activeToken = get().portalAuth.token;
      const activeSession = get().currentSession;
      if (!activeToken) {
        set({ lakehouseStatusMessage: "Sign in to browse the R2 lakehouse." });
        return;
      }
      busy = true;
      const activeGeneration = ++refreshGeneration;
      set({
        isLakehouseLoading: true,
        lakehouseStatusMessage: "Reading the list of the R2 lakehouse...",
      });
      try {
        const tree = await reloadTree(get().lakehouseCatalog, activeToken);
        if (get().portalAuth.token !== activeToken || get().currentSession !== activeSession)
          return;
        set({
          lakehouseCatalog: tree,
          lakehouseStatusMessage: "Lakehouse loaded. Select a dataset to query.",
        });
      } catch (error) {
        const authFailure = handleAuthFailure(activeToken, error);
        if (get().portalAuth.token === activeToken && get().currentSession === activeSession) {
          const message = authFailure
            ? "Portal authorization expired or was denied. Sign in again."
            : `Catalog refresh error: ${messageOf(error)}`;
          set({ lakehouseStatusMessage: message });
          toast.error(message);
        }
        throw error;
      } finally {
        busy = false;
        if (activeGeneration === refreshGeneration) set({ isLakehouseLoading: false });
      }
    },

    toggleLakehouseLayer: async (layerName) => {
      if (busy) return;
      const layer = get().lakehouseCatalog.find((item) => item.name === layerName);
      if (!layer) return;
      let updated = { ...layer, expanded: !layer.expanded };
      const replace = () =>
        set({
          lakehouseCatalog: get().lakehouseCatalog.map((item) =>
            item.name === layerName ? updated : item
          ),
        });
      replace();
      const activeToken = get().portalAuth.token;
      if (!updated.expanded || updated.loaded || !activeToken) return;
      busy = true;
      set({ isLakehouseLoading: true, lakehouseStatusMessage: `Loading '${layerName}'...` });
      try {
        updated = await loadLayer(updated, activeToken);
        if (get().portalAuth.token !== activeToken) return;
        replace();
        set({
          lakehouseStatusMessage: `Found ${updated.children.length} dataset(s) in '${layerName}'.`,
        });
      } catch (error) {
        const authFailure = handleAuthFailure(activeToken, error);
        if (get().portalAuth.token === activeToken) {
          set({
            lakehouseStatusMessage: authFailure
              ? "Portal authorization expired or was denied. Sign in again."
              : `Error loading '${layerName}': ${messageOf(error)}`,
          });
        }
      } finally {
        busy = false;
        set({ isLakehouseLoading: false });
      }
    },

    toggleLakehouseTable: async (layerName, tableName) => {
      if (busy) return;
      const table = get()
        .lakehouseCatalog.find((item) => item.name === layerName)
        ?.children.find((item) => item.name === tableName);
      if (!table) return;
      let updated = { ...table, expanded: !table.expanded };
      const replace = () =>
        set({
          lakehouseCatalog: get().lakehouseCatalog.map((layer) =>
            layer.name === layerName
              ? {
                  ...layer,
                  children: layer.children.map((item) =>
                    item.name === tableName ? updated : item
                  ),
                }
              : layer
          ),
        });
      replace();
      const activeToken = get().portalAuth.token;
      if (!updated.expanded || updated.loaded || !activeToken) return;
      busy = true;
      set({
        isLakehouseLoading: true,
        lakehouseStatusMessage: `Loading files for '${tableName}'...`,
      });
      try {
        updated = await loadTableFiles(updated, activeToken);
        if (get().portalAuth.token !== activeToken) return;
        replace();
        set({
          lakehouseStatusMessage: `Found ${updated.children.length} file(s) in '${tableName}'.`,
        });
      } catch (error) {
        const authFailure = handleAuthFailure(activeToken, error);
        if (get().portalAuth.token === activeToken) {
          set({
            lakehouseStatusMessage: authFailure
              ? "Portal authorization expired or was denied. Sign in again."
              : `Error loading '${tableName}': ${messageOf(error)}`,
          });
        }
      } finally {
        busy = false;
        set({ isLakehouseLoading: false });
      }
    },
    selectLakehouseDataset: (layerName, tableName) => select(layerName, tableName),
    selectLakehouseFile: (layerName, tableName, fileId) => select(layerName, tableName, fileId),
    prepareLakehouseQuery,
    preparePublishedTablesForQuery,
  };
};
