/** The layers with their tables and files, and the search among the kept indicators of DBW. */
import { useState } from "react";
import {
  ChevronRight,
  ChevronDown,
  Folder,
  FileSpreadsheet,
  Table as TableIcon,
} from "lucide-react";
import { useDuckStore } from "@/store";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { qualifyTable } from "@/lib/sqlSanitize";
import { setSqlRelationDragData } from "@/lib/sqlTableActions";
import { TableActions } from "./TableActions";
import { formatBytes, useLayerActions } from "./layerActions";

interface Props {
  onSqlAction?: () => void;
}

export function LayerTree({ onSqlAction }: Props) {
  const lakehouseCatalog = useDuckStore((s) => s.lakehouseCatalog);
  const lakehouseLanding = useDuckStore((s) => s.lakehouseLanding);
  const activeLakehouseDataset = useDuckStore((s) => s.activeLakehouseDataset);
  const activeLakehouseLayer = useDuckStore((s) => s.activeLakehouseLayer);
  const toggleLakehouseLayer = useDuckStore((s) => s.toggleLakehouseLayer);
  const toggleLakehouseTable = useDuckStore((s) => s.toggleLakehouseTable);
  const { handleSelectDataset, handleSelectFile, openLayerExplorer } =
    useLayerActions();
  const [dbwIndicatorSearch, setDbwIndicatorSearch] = useState("");
  const hasRetainedDbw = lakehouseLanding?.snapshots.some(
    ({ manifest }) => manifest.kind === "retained_bronze_snapshot",
  );
  const retainedDbw = lakehouseLanding?.snapshots.find(
    ({ manifest }) => manifest.kind === "retained_bronze_snapshot",
  );
  const dbwIndicators =
    retainedDbw?.manifest.kind === "retained_bronze_snapshot"
      ? retainedDbw.manifest.indicators
      : [];
  const dbwSearchTerm = dbwIndicatorSearch.trim().toLocaleLowerCase();
  const matchingDbwIndicators = dbwSearchTerm
    ? dbwIndicators
        .filter((indicator) =>
          `${indicator.indicator_id} ${indicator.indicator_name} ${indicator.indicator_name_en} ${indicator.taxonomy_path}`
            .toLocaleLowerCase()
            .includes(dbwSearchTerm),
        )
        .sort((left, right) => {
          const exact = Number(dbwSearchTerm);
          if (Number.isInteger(exact) && left.indicator_id === exact) return -1;
          if (Number.isInteger(exact) && right.indicator_id === exact) return 1;
          return left.indicator_id - right.indicator_id;
        })
    : [];

  const dbwSearch = hasRetainedDbw && (
    <div className="space-y-1 border-b px-3 py-2 text-[11px]">
      <div className="font-medium">Dated retained DBW Bronze snapshot</div>
      <div className="text-muted-foreground">
        Search the audited Polish or English taxonomy, then select one published
        indicator or an explicit part. Pending indicators remain visible while
        publication advances.
      </div>
      <Input
        value={dbwIndicatorSearch}
        onChange={(event) => setDbwIndicatorSearch(event.target.value)}
        placeholder="Search DBW indicator name or ID"
        className="h-7 text-xs"
      />
      <div className="text-muted-foreground">
        {dbwSearchTerm
          ? `${matchingDbwIndicators.length.toLocaleString()} of ${dbwIndicators.length.toLocaleString()} indicators match; showing the first 50.`
          : `${dbwIndicators.length.toLocaleString()} indicators indexed. Enter a name or ID to choose one.`}
      </div>
      {dbwSearchTerm && (
        <div className="max-h-48 space-y-1 overflow-y-auto">
          {matchingDbwIndicators.slice(0, 50).map((indicator) => {
            const base = `gus_dbw_observations__indicator_${indicator.indicator_id}`;
            const total = indicator.parts.reduce(
              (sum, part) => sum + (part.size ?? 0),
              0,
            );
            const large = total > 64 * 1024 * 1024;
            return (
              <div
                key={indicator.indicator_id}
                className="rounded border px-2 py-1"
              >
                <div className="font-medium">
                  {indicator.indicator_id} ·{" "}
                  {indicator.indicator_name_en || indicator.indicator_name}
                </div>
                <div className="text-muted-foreground">
                  {indicator.taxonomy_path}
                </div>
                {indicator.status === "pending" ? (
                  <div className="text-amber-600">
                    Pending query-fragment publication
                  </div>
                ) : large ? (
                  <div className="mt-1 flex flex-wrap gap-1">
                    {indicator.parts.map((part, index) => (
                      <Button
                        key={part.id}
                        size="sm"
                        variant="outline"
                        className="h-6 px-2 text-[10px]"
                        onClick={() =>
                          handleSelectDataset(
                            "02_bronze",
                            `${base}__part_${index + 1}`,
                          )
                        }
                      >
                        Part {index + 1}/{indicator.parts.length} ·{" "}
                        {formatBytes(part.size ?? 0)}
                      </Button>
                    ))}
                  </div>
                ) : (
                  <Button
                    size="sm"
                    variant="outline"
                    className="mt-1 h-6 px-2 text-[10px]"
                    onClick={() => handleSelectDataset("02_bronze", base)}
                  >
                    Load selected indicator · {formatBytes(total)}
                  </Button>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );

  const renderTables = (layer: (typeof lakehouseCatalog)[number]) => (
    <div className="ml-3 pl-2 border-l border-border/60 space-y-0.5 mt-0.5">
      {layer.children.length === 0 ? (
        <div className="py-1 px-2 text-[11px] text-muted-foreground italic">
          {layer.loaded ? "No datasets found" : "Click to expand & load…"}
        </div>
      ) : (
        layer.children
          .filter((table) => {
            return !table.name.startsWith("gus_dbw_observations__indicator_");
          })
          .map((table) => {
            const isActive =
              table.name === activeLakehouseDataset &&
              layer.name === activeLakehouseLayer;
            const relation = qualifyTable(undefined, layer.name, table.name);
            return (
              <div key={table.name} className="space-y-0.5">
                {/* Table / Dataset Row */}
                <div
                  className={`flex items-center gap-1.5 py-1 px-1.5 rounded cursor-pointer group ${
                    isActive
                      ? "bg-amber-500/15 text-amber-600 dark:text-amber-400 font-semibold"
                      : "hover:bg-muted/60 text-foreground"
                  }`}
                  draggable
                  onDragStart={(event) =>
                    setSqlRelationDragData(event.dataTransfer, relation)
                  }
                >
                  <button
                    type="button"
                    className="shrink-0 rounded p-0.5 hover:bg-muted"
                    onClick={(e) => {
                      e.stopPropagation();
                      toggleLakehouseTable(layer.name, table.name);
                    }}
                  >
                    {table.expanded ? (
                      <ChevronDown className="h-3 w-3 text-muted-foreground" />
                    ) : (
                      <ChevronRight className="h-3 w-3 text-muted-foreground" />
                    )}
                  </button>

                  <div
                    className="flex min-w-0 flex-1 items-center gap-1.5"
                    onClick={() => handleSelectDataset(layer.name, table.name)}
                  >
                    <TableIcon className="h-3.5 w-3.5 text-blue-500 shrink-0" />
                    <span
                      className="truncate text-[11px]"
                      title={`${table.label ?? table.name} · SQL: ${table.name}`}
                    >
                      {layer.name === "02_bronze"
                        ? table.name
                        : (table.label ?? table.name)}
                    </span>
                    {table.name === "gus_dbw_observations" &&
                      table.children.length === 0 && (
                        <span className="text-[10px] text-muted-foreground">
                          Full table unavailable
                        </span>
                      )}
                  </div>

                  <TableActions
                    relation={relation}
                    displayName={table.name}
                    onSqlAction={onSqlAction}
                  />
                </div>

                {/* Files in Dataset */}
                {table.expanded && table.children && (
                  <div className="ml-4 pl-2 border-l border-border/40 space-y-0.5">
                    {table.children.length === 0 ? (
                      <div className="py-0.5 px-2 text-[10px] text-muted-foreground italic">
                        No data files
                      </div>
                    ) : (
                      table.children.map((file) => (
                        <div
                          key={file.id}
                          className="flex items-center gap-1.5 py-0.5 px-1.5 rounded hover:bg-muted/40 cursor-pointer text-[11px] text-muted-foreground hover:text-foreground"
                          onClick={() =>
                            handleSelectFile(
                              layer.name,
                              table.name,
                              file.name,
                              file.id,
                            )
                          }
                        >
                          <FileSpreadsheet className="h-3 w-3 text-emerald-500 shrink-0" />
                          <span className="truncate font-mono">
                            {file.name}
                          </span>
                        </div>
                      ))
                    )}
                  </div>
                )}
              </div>
            );
          })
      )}
    </div>
  );

  return (
    <>
      {lakehouseCatalog
        .filter((layer) => layer.name !== "01_landing")
        .map((layer) => (
          <div key={layer.name} className="select-none">
            {/* Layer Row */}
            <div
              className={`flex w-full items-center gap-1 rounded hover:bg-muted/70 ${
                layer.expanded ? "font-medium" : "text-muted-foreground"
              }`}
            >
              <button
                type="button"
                aria-label={
                  layer.expanded
                    ? `Collapse ${layer.name}`
                    : `Expand ${layer.name}`
                }
                aria-expanded={layer.expanded}
                className="flex h-9 w-7 shrink-0 items-center justify-center rounded hover:bg-muted"
                onClick={() => toggleLakehouseLayer(layer.name)}
              >
                {layer.expanded ? (
                  <ChevronDown className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
                ) : (
                  <ChevronRight className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
                )}
              </button>
              <button
                type="button"
                className="flex min-w-0 flex-1 items-center gap-1.5 py-1 text-left"
                onClick={() =>
                  void openLayerExplorer(
                    layer.name,
                    layer.name.replace(/^0\d_/, "").replace(/_/g, " "),
                  )
                }
              >
                <Folder className="h-3.5 w-3.5 text-amber-500 shrink-0" />
                <span className="truncate">{layer.name}</span>
              </button>
              {layer.children.length > 0 && (
                <span className="mr-1 text-[10px] text-muted-foreground font-mono">
                  {
                    layer.children.filter(
                      (table) =>
                        !table.name.startsWith(
                          "gus_dbw_observations__indicator_",
                        ),
                    ).length
                  }
                </span>
              )}
            </div>

            {/* Datasets / Tables in Layer */}
            {layer.expanded && (
              <>
                {layer.name === "02_bronze" && dbwSearch}
                {renderTables(layer)}
              </>
            )}
          </div>
        ))}
    </>
  );
}
