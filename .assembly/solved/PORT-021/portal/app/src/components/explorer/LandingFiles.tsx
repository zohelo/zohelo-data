/** The original files of Landing, folder by folder, with what can be done with each. */
import { useState } from "react";
import {
  ChevronRight,
  ChevronDown,
  Folder,
  FileSpreadsheet,
  RefreshCw,
  EllipsisVertical,
} from "lucide-react";
import { useDuckStore } from "@/store";
import { Button } from "@/components/ui/button";
import { qualifyTable } from "@/lib/sqlSanitize";
import type { R2ExplorerCrumb } from "@/lib/r2ExplorerTabs";
import {
  isNativeFolder,
  nativePreviewFormat,
  NATIVE_PREVIEW_LIMIT_BYTES,
} from "@/services/lakehouse";
import { FileDetails } from "./FileDetails";
import { formatBytes, useLayerActions } from "./layerActions";

interface Props {
  onSqlAction?: () => void;
}

// Display aliases only: discovery and identity use the migrated source objects.
const sourceLabels: Record<string, string> = {
  eurostat: "Eurostat",
  gleif: "GLEIF",
  gugik_prg: "GUGiK PRG",
  gus_bdl: "GUS BDL",
  gus_dbw: "GUS DBW",
  gus_teryt: "GUS TERYT",
  mf_biala_lista: "MF VAT White List",
  nbp: "NBP",
  world_bank_wdi: "World Bank WDI",
  opendata_org: "OpenData.org",
};

export function LandingFiles({ onSqlAction }: Props) {
  const portalAuth = useDuckStore((s) => s.portalAuth);
  const nativeRoot = useDuckStore((s) => s.nativeLandingRoot);
  const nativeChildren = useDuckStore((s) => s.nativeLandingChildren);
  const nativeLoading = useDuckStore((s) => s.nativeLandingLoading);
  const nativeError = useDuckStore((s) => s.nativeLandingError);
  const nativeSelected = useDuckStore((s) => s.nativeLandingSelected);
  const nativeActionError = useDuckStore((s) => s.nativeLandingActionError);
  const nativeMetadataTables = useDuckStore((s) => s.nativeMetadataTables);
  const nativeMetadataLoading = useDuckStore((s) => s.nativeMetadataLoading);
  const nativeMetadataProgress = useDuckStore((s) => s.nativeMetadataProgress);
  const nativeMetadataError = useDuckStore((s) => s.nativeMetadataError);
  const loadNativeMetadataTable = useDuckStore(
    (s) => s.loadNativeMetadataTable,
  );
  const cancelNativeMetadataScan = useDuckStore(
    (s) => s.cancelNativeMetadataScan,
  );
  const loadNativeFolder = useDuckStore((s) => s.loadNativeLandingFolder);
  const previewNativeFile = useDuckStore((s) => s.previewNativeLandingFile);
  const refreshNative = useDuckStore((s) => s.refreshNativeLanding);
  const [nativeOpen, setNativeOpen] = useState(true);
  const [nativeDetails, setNativeDetails] = useState<{
    root: typeof nativeRoot;
    id: string;
  } | null>(null);
  const [folderExpansion, setFolderExpansion] = useState<{
    root: typeof nativeRoot;
    ids: ReadonlySet<string>;
  }>(() => ({ root: null, ids: new Set() }));
  const openFolders =
    folderExpansion.root === nativeRoot
      ? folderExpansion.ids
      : new Set<string>();
  const {
    openPreview,
    openExplorerTab,
    openLayerExplorer,
    handleNativeAction,
    popupBlocked,
    unavailableAction,
  } = useLayerActions();

  const renderNativeFolder = (
    folderId: string,
    depth = 0,
    parentPath = "01_landing",
    parentCrumbs: R2ExplorerCrumb[] = [],
  ): React.ReactNode => {
    const state = nativeChildren[folderId];
    if (!state) return null;
    return (
      <div
        className={depth < 3 ? "border-l pl-2" : "border-l pl-1"}
        data-native-depth={depth}
      >
        {state.loading && (
          <div role="status" className="text-muted-foreground">
            Loading folder pages…
          </div>
        )}
        {state.error && (
          <div role="alert" className="text-destructive">
            {state.error}{" "}
            <Button
              size="sm"
              variant="outline"
              onClick={() => loadNativeFolder(folderId)}
            >
              Retry
            </Button>
          </div>
        )}
        {state.loaded && state.files.length === 0 && (
          <div className="text-muted-foreground italic">Empty folder</div>
        )}
        {state.loaded &&
          state.files.map((file) => {
            const folder = isNativeFolder(file);
            const expanded = openFolders.has(file.id);
            const loadedChild = nativeChildren[file.id];
            const preview = nativePreviewFormat(file);
            const selected = nativeSelected === file.id;
            const detailsOpen =
              nativeDetails?.root === nativeRoot &&
              nativeDetails?.id === file.id;
            const label =
              folder && depth === 0
                ? (sourceLabels[file.name] ?? file.name)
                : file.name;
            const logicalPath = `${parentPath}/${file.name}`;
            const folderCrumbs = folder
              ? [
                  ...parentCrumbs,
                  { id: file.id, name: file.name, path: logicalPath },
                ]
              : parentCrumbs;
            const toggleDetails = () =>
              setNativeDetails(
                detailsOpen ? null : { root: nativeRoot, id: file.id },
              );
            return (
              <div
                key={file.id}
                data-native-id={file.id}
                data-native-folder={folder ? "true" : "false"}
                className="min-w-0"
              >
                <div
                  className={`flex min-w-0 items-center gap-1 rounded hover:bg-muted/60 ${detailsOpen ? "bg-muted/60" : ""}`}
                >
                  {folder ? (
                    <>
                      <button
                        type="button"
                        aria-expanded={expanded}
                        aria-label={`${expanded ? "Collapse" : "Expand"} ${file.name}`}
                        className="flex h-11 w-7 sm:h-9 shrink-0 items-center justify-center rounded hover:bg-muted"
                        onClick={() => {
                          setFolderExpansion(() => {
                            const next = new Set(openFolders);
                            if (next.has(file.id)) next.delete(file.id);
                            else next.add(file.id);
                            return { root: nativeRoot, ids: next };
                          });
                          if (!loadedChild?.loaded && !loadedChild?.loading)
                            void loadNativeFolder(file.id);
                        }}
                      >
                        {expanded ? (
                          <ChevronDown className="h-3 w-3 shrink-0" />
                        ) : (
                          <ChevronRight className="h-3 w-3 shrink-0" />
                        )}
                      </button>
                      <button
                        type="button"
                        title={logicalPath}
                        className="flex min-h-11 sm:min-h-9 flex-1 items-center gap-1.5 py-1 text-left min-w-0"
                        onClick={() => openExplorerTab(folderCrumbs, label)}
                      >
                        <Folder className="h-4 w-4 shrink-0 text-amber-500" />
                        <span className="break-words min-w-0">{label}</span>
                      </button>
                    </>
                  ) : (
                    <button
                      type="button"
                      aria-expanded={detailsOpen}
                      aria-label={`File ${file.name}`}
                      title={logicalPath}
                      className="flex min-h-11 sm:min-h-9 min-w-0 flex-1 items-center gap-1.5 py-1 text-left"
                      onClick={toggleDetails}
                    >
                      <FileSpreadsheet className="h-4 w-4 shrink-0 text-muted-foreground" />
                      <span className="break-all">{file.name}</span>
                    </button>
                  )}
                  {!folder && file.size !== undefined && (
                    <span className="shrink-0 text-[10px] text-muted-foreground">
                      {formatBytes(file.size)}
                    </span>
                  )}
                  <button
                    type="button"
                    aria-label={`Actions for ${file.name}`}
                    aria-expanded={detailsOpen}
                    className="flex h-11 w-9 sm:h-9 shrink-0 items-center justify-center rounded hover:bg-muted"
                    onClick={toggleDetails}
                  >
                    <EllipsisVertical className="h-4 w-4" />
                  </button>
                </div>
                {detailsOpen && (
                  <div className="mb-2 space-y-2 rounded bg-muted/30 p-2 text-[11px]">
                    <div className="flex items-start justify-between gap-2 rounded border bg-background/50 px-2 py-1.5">
                      <div className="min-w-0">
                        <div className="font-medium text-foreground">
                          R2 location
                        </div>
                        <div className="break-all text-muted-foreground">
                          <span className="font-medium">Bucket:</span>{" "}
                          zohelo-landing-prod
                        </div>
                        <div className="break-all font-mono text-muted-foreground">
                          {logicalPath}
                          {folder ? "/" : ""}
                        </div>
                      </div>
                      <Button
                        size="sm"
                        variant="ghost"
                        className="h-7 shrink-0 px-2 text-[10px]"
                        onClick={() =>
                          void navigator.clipboard?.writeText(logicalPath)
                        }
                      >
                        Copy path
                      </Button>
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {folder &&
                        depth === 0 &&
                        nativeMetadataTables[file.id] && (
                          <Button
                            size="sm"
                            variant="outline"
                            className="min-h-9 h-auto whitespace-normal text-xs"
                            disabled={!!nativeMetadataLoading}
                            onClick={async () => {
                              const target = await loadNativeMetadataTable(
                                file.id,
                              );
                              await openPreview(
                                target,
                                `Landing/${file.name} file metadata`,
                              );
                              if (target) onSqlAction?.();
                            }}
                          >
                            {nativeMetadataLoading === file.id
                              ? nativeMetadataProgress?.phase === "cancelling"
                                ? "Cancelling scan…"
                                : "Scanning metadata…"
                              : "Query file metadata"}
                          </Button>
                        )}
                      {nativeMetadataLoading === file.id && (
                        <Button
                          size="sm"
                          variant="outline"
                          className="min-h-9 h-auto text-xs"
                          disabled={
                            nativeMetadataProgress?.phase === "cancelling"
                          }
                          onClick={cancelNativeMetadataScan}
                        >
                          Cancel scan
                        </Button>
                      )}
                      {!folder && (
                        <Button
                          size="sm"
                          variant="outline"
                          className="min-h-9 h-auto whitespace-normal text-xs"
                          onClick={() => void handleNativeAction(file, "open")}
                        >
                          Open from R2
                        </Button>
                      )}
                      {!folder && file.capabilities?.canDownload && (
                        <Button
                          size="sm"
                          variant="outline"
                          className="min-h-9 h-auto whitespace-normal text-xs"
                          onClick={() =>
                            void handleNativeAction(file, "download")
                          }
                        >
                          Download from R2
                        </Button>
                      )}
                      {!folder && preview && (
                        <Button
                          size="sm"
                          variant="outline"
                          className="min-h-9 h-auto whitespace-normal text-xs"
                          onClick={async () => {
                            const target = await previewNativeFile(
                              file.parentId,
                              file.id,
                            );
                            await openPreview(target, `Landing/${file.name}`);
                            if (target) onSqlAction?.();
                          }}
                        >
                          Preview in SQL
                        </Button>
                      )}
                    </div>
                    {folder && depth === 0 && nativeMetadataTables[file.id] && (
                      <p className="break-all text-muted-foreground">
                        SQL:{" "}
                        {qualifyTable(
                          undefined,
                          "01_landing",
                          nativeMetadataTables[file.id],
                        )}
                      </p>
                    )}
                    {nativeMetadataLoading === file.id &&
                      nativeMetadataProgress && (
                        <p role="status" className="text-muted-foreground">
                          {
                            {
                              folders: "Finding folders",
                              files: "Reading file metadata",
                              verifying: "Checking folders",
                              publishing: "Preparing SQL",
                              cancelling: "Cancelling",
                            }[nativeMetadataProgress.phase]
                          }
                          : {nativeMetadataProgress.folders.toLocaleString()}{" "}
                          folders,{" "}
                          {nativeMetadataProgress.files.toLocaleString()} files,{" "}
                          {nativeMetadataProgress.listPages.toLocaleString()} R2
                          index pages;{" "}
                          {Math.round(
                            (Date.now() - nativeMetadataProgress.startedAtMs) /
                              1000,
                          )}
                          s elapsed.
                        </p>
                      )}
                    {!folder && !preview && (
                      <p className="text-muted-foreground">
                        Preview unavailable for this file. Open or download the
                        original from R2.
                      </p>
                    )}
                    <FileDetails file={file} />
                    {selected && nativeActionError && (
                      <div role="alert" className="text-destructive">
                        {nativeActionError}
                      </div>
                    )}
                    {selected &&
                      unavailableAction?.startsWith(`${file.id}:`) && (
                        <div role="alert" className="text-destructive">
                          R2 could not provide a safe{" "}
                          {unavailableAction.endsWith(":download")
                            ? "download"
                            : "view"}{" "}
                          link for this file.
                        </div>
                      )}
                    {detailsOpen && popupBlocked && (
                      <p className="text-muted-foreground">
                        Allow popups and retry to open the R2 object.
                      </p>
                    )}
                  </div>
                )}
                {folder &&
                  expanded &&
                  renderNativeFolder(
                    file.id,
                    depth + 1,
                    logicalPath,
                    folderCrumbs,
                  )}
              </div>
            );
          })}
      </div>
    );
  };

  if (!portalAuth.isAuthenticated) return null;
  return (
    <section aria-label="Landing" className="mb-1 min-w-0">
      <div className="flex items-center gap-1 px-1.5 font-medium">
        <button
          type="button"
          className="flex h-11 w-7 sm:h-9 shrink-0 items-center justify-center rounded hover:bg-muted"
          aria-expanded={nativeOpen}
          aria-label={nativeOpen ? "Collapse Landing" : "Expand Landing"}
          onClick={() => setNativeOpen((value) => !value)}
        >
          {nativeOpen ? (
            <ChevronDown className="h-3.5 w-3.5" />
          ) : (
            <ChevronRight className="h-3.5 w-3.5" />
          )}
        </button>
        <button
          type="button"
          className="flex min-h-11 sm:min-h-9 flex-1 items-center gap-1.5 text-left"
          onClick={() =>
            void openLayerExplorer("01_landing", "Landing", nativeRoot?.id)
          }
        >
          <Folder className="h-4 w-4 text-amber-500" />
          Landing
        </button>
        <Button
          size="icon"
          variant="ghost"
          className="h-11 w-9 sm:h-9"
          aria-label="Refresh Landing"
          disabled={nativeLoading}
          onClick={() => {
            setFolderExpansion({ root: null, ids: new Set() });
            setNativeDetails(null);
            void refreshNative();
          }}
        >
          <RefreshCw
            className={`h-3.5 w-3.5 ${nativeLoading ? "animate-spin" : ""}`}
          />
        </Button>
      </div>
      {nativeOpen && (
        <div className="min-w-0 space-y-1 pl-3">
          <p className="px-2 pb-1 text-[11px] text-muted-foreground">
            Original files, grouped by source.
          </p>
          {nativeLoading && <div role="status">Finding Landing folder…</div>}
          {nativeError && (
            <div role="alert" className="text-destructive">
              {nativeError}{" "}
              <Button
                size="sm"
                variant="outline"
                onClick={() => void refreshNative()}
              >
                Retry
              </Button>
            </div>
          )}
          {nativeRoot &&
            renderNativeFolder(nativeRoot.id, 0, "01_landing", [
              { id: nativeRoot.id, name: "01_landing", path: "01_landing" },
            ])}
          {nativeMetadataError && (
            <div role="alert" className="px-2 text-destructive">
              {nativeMetadataError}
            </div>
          )}
          <details className="px-2 pt-1 text-[11px] text-muted-foreground">
            <summary className="cursor-pointer py-2">About these files</summary>
            <p className="pb-2">
              Browse the migrated original files in private Cloudflare R2. Open
              or download them from R2. Supported files up to{" "}
              {formatBytes(NATIVE_PREVIEW_LIMIT_BYTES)} can be previewed in SQL.
              Each preview replaces the previous one and is cleared on refresh
              or disconnect. A folder listing does not establish complete source
              coverage. Query file metadata on a source folder to scan its full
              nested tree into a browser-local SQL table. A row describes one
              original file; source creation/modification dates are not provider
              refresh dates. Migrated shortcut aliases are resolved through the
              R2 index.
            </p>
          </details>
        </div>
      )}
    </section>
  );
}
