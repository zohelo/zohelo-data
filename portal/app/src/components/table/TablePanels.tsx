/** What stands around the result table: the panels for columns and for the view, the menu "Export" and the pages. */
import React, { useMemo } from "react";
import type { Table } from "@tanstack/react-table";
import {
  ChevronDown,
  Download,
  FileArchive,
  FileJson,
  FileSpreadsheet,
  FileText,
  FolderOpen,
  Search,
  X,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
  DropdownMenuSub,
  DropdownMenuSubTrigger,
  DropdownMenuSubContent,
  DropdownMenuSeparator,
} from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import { useDuckStore } from "@/store";
import { exportAs, saveTo, ways } from "./exportFiles";
import type { DataRow } from "./TableHead";

/** Sentinel page size meaning "show everything, virtualized" (the default). */
export const ALL_ROWS = Number.MAX_SAFE_INTEGER;

/**
 * Column visibility panel. Defined at module level on purpose: defining it
 * inside DuckUITable recreated the component type on every parent render,
 * remounting the panel and dropping input focus on each keystroke (the
 * "filter deselects while typing" bug from the Show HN thread).
 */
interface ColumnSelectorPanelProps {
  columnKeys: string[];
  enabledColumns: Record<string, boolean>;
  filter: string;
  onFilterChange: (value: string) => void;
  onToggleColumn: (columnId: string) => void;
  onToggleAll: (value: boolean) => void;
  onClose: () => void;
}

export const ColumnSelectorPanel: React.FC<ColumnSelectorPanelProps> = React.memo(
  ({
    columnKeys,
    enabledColumns,
    filter,
    onFilterChange,
    onToggleColumn,
    onToggleAll,
    onClose,
  }) => {
    const filteredColumnKeys = useMemo(() => {
      if (!filter) return columnKeys;
      return columnKeys.filter((key) => key.toLowerCase().includes(filter.toLowerCase()));
    }, [columnKeys, filter]);

    const visibleCount = columnKeys.filter((key) => enabledColumns[key] !== false).length;
    const totalCount = columnKeys.length;

    return (
      <Card className="column-selector-panel absolute right-0 top-12 z-20 w-[350px] bg-background shadow-lg rounded-md border p-2">
        <CardContent className="p-2">
          <div className="flex justify-between items-center mb-2">
            <h3 className="text-sm font-semibold">
              Toggle Columns{" "}
              <span className="text-xs text-muted-foreground">
                ({visibleCount}/{totalCount})
              </span>
            </h3>
            <div className="flex gap-1">
              <Button
                variant="outline"
                size="sm"
                className="h-7 px-1.5 text-xs"
                onClick={() => onToggleAll(true)}
              >
                All
              </Button>
              <Button
                variant="outline"
                size="sm"
                className="h-7 px-1.5 text-xs"
                onClick={() => onToggleAll(false)}
              >
                None
              </Button>
              <Button variant="ghost" size="sm" className="h-7 w-7 p-0" onClick={onClose}>
                <X className="h-4 w-4" />
              </Button>
            </div>
          </div>
          <div className="relative mb-3">
            <Search className="absolute left-2 top-1/2 transform -translate-y-1/2 h-3 w-3 text-muted-foreground" />
            <Input
              value={filter}
              onChange={(e) => onFilterChange(e.target.value)}
              placeholder="Filter columns..."
              className="pl-7 h-7 text-xs w-full"
            />
            {filter && (
              <Button
                variant="ghost"
                size="sm"
                className="absolute right-1 top-1/2 transform -translate-y-1/2 h-5 w-5 p-0"
                onClick={() => onFilterChange("")}
              >
                <X className="h-3 w-3" />
              </Button>
            )}
          </div>
          <div className="h-[350px] pr-1 overflow-y-auto space-y-1">
            {filteredColumnKeys.map((columnId) => (
              <div key={columnId} className="flex items-center space-x-2 pl-1">
                <Checkbox
                  id={`column-sel-${columnId}`}
                  checked={enabledColumns[columnId] !== false}
                  onCheckedChange={() => onToggleColumn(columnId)}
                />
                <label
                  htmlFor={`column-sel-${columnId}`}
                  className="text-xs cursor-pointer truncate max-w-[240px]"
                  title={columnId}
                >
                  {columnId}
                </label>
              </div>
            ))}
            {filteredColumnKeys.length === 0 && (
              <div className="text-xs text-muted-foreground text-center py-2">
                No columns match your filter.
              </div>
            )}
          </div>
        </CardContent>
      </Card>
    );
  }
);
ColumnSelectorPanel.displayName = "ColumnSelectorPanel";

interface SpreadsheetOptionsPanelProps {
  showRowNumbers: boolean;
  zebraStripes: boolean;
  showGridLines: boolean;
  onShowRowNumbers: (value: boolean) => void;
  onZebraStripes: (value: boolean) => void;
  onShowGridLines: (value: boolean) => void;
  onClose: () => void;
}

export const SpreadsheetOptionsPanel: React.FC<SpreadsheetOptionsPanelProps> = React.memo(
  ({
    showRowNumbers,
    zebraStripes,
    showGridLines,
    onShowRowNumbers,
    onZebraStripes,
    onShowGridLines,
    onClose,
  }) => (
    <Card className="spreadsheet-options-panel absolute right-0 top-12 z-20 w-[300px] bg-background shadow-lg rounded-md border p-2">
      <CardContent className="p-2">
        <div className="flex justify-between items-center mb-3">
          <h3 className="text-sm font-semibold">Spreadsheet Options</h3>
          <Button variant="ghost" size="sm" className="h-7 w-7 p-0" onClick={onClose}>
            <X className="h-4 w-4" />
          </Button>
        </div>
        <div className="space-y-3">
          {(
            [
              ["show-row-numbers", "Show row numbers", showRowNumbers, onShowRowNumbers],
              ["zebra-stripes", "Zebra stripes", zebraStripes, onZebraStripes],
              ["show-grid-lines", "Show grid lines", showGridLines, onShowGridLines],
            ] as const
          ).map(([id, label, value, onChange]) => (
            <div key={id} className="flex items-center space-x-2">
              <Checkbox
                id={id}
                checked={value}
                onCheckedChange={(checked) => onChange(checked === true)}
              />
              <label htmlFor={id} className="text-xs cursor-pointer">
                {label}
              </label>
            </div>
          ))}
        </div>
      </CardContent>
    </Card>
  )
);
SpreadsheetOptionsPanel.displayName = "SpreadsheetOptionsPanel";

const ICONS = { csv: FileText, json: FileJson, xlsx: FileSpreadsheet, parquet: FileArchive };

/** The menu "Export" with "Save to Folder" for every folder that is mounted. */
export function ExportMenu({ result }: { result: () => { rows: DataRow[]; columns: string[] } }) {
  const mountedFolders = useDuckStore((state) => state.mountedFolders);
  const offered = ways(result().rows.length);
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button
          variant="outline"
          size="sm"
          className="h-8 text-xs"
          title="Export data in various formats"
        >
          <Download className="mr-1 h-3.5 w-3.5" />
          Export
          <ChevronDown className="ml-1 h-3 w-3" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end">
        {offered.map(({ format, label, refused }) => (
          <DropdownMenuItem
            key={format}
            disabled={!!refused}
            title={refused}
            onClick={() => exportAs(format, result())}
          >
            <Download className="mr-2 h-3.5 w-3.5" />
            {label}
            {refused && <span className="ml-2 text-xs">{refused}</span>}
          </DropdownMenuItem>
        ))}

        {/* Save to Folder submenu */}
        {mountedFolders.length > 0 && (
          <>
            <DropdownMenuSeparator />
            <DropdownMenuSub>
              <DropdownMenuSubTrigger>
                <FolderOpen className="mr-2 h-3.5 w-3.5" />
                Save to Folder
              </DropdownMenuSubTrigger>
              <DropdownMenuSubContent>
                {mountedFolders.map((folder) => (
                  <DropdownMenuSub key={folder.id}>
                    <DropdownMenuSubTrigger>
                      <FolderOpen className="mr-2 h-3.5 w-3.5" />
                      {folder.name}
                    </DropdownMenuSubTrigger>
                    <DropdownMenuSubContent>
                      {offered.map(({ format, label, refused }) => {
                        const Icon = ICONS[format];
                        return (
                          <DropdownMenuItem
                            key={format}
                            disabled={!!refused}
                            title={refused}
                            onClick={() => saveTo(folder, format, result())}
                          >
                            <Icon className="mr-2 h-3.5 w-3.5" />
                            {label.replace("Export", "Save")}
                            {refused && <span className="ml-2 text-xs">{refused}</span>}
                          </DropdownMenuItem>
                        );
                      })}
                    </DropdownMenuSubContent>
                  </DropdownMenuSub>
                ))}
              </DropdownMenuSubContent>
            </DropdownMenuSub>
          </>
        )}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

/** The pages: their buttons and how many rows one has. */
export function Pages({ table }: { table: Table<DataRow> }) {
  const [back, on] = [table.getCanPreviousPage(), table.getCanNextPage()];
  const pages: [string, string, boolean, () => void][] = [
    ["First page", "««", back, () => table.setPageIndex(0)],
    ["Previous page", "«", back, () => table.previousPage()],
    ["Next page", "»", on, () => table.nextPage()],
    ["Last page", "»»", on, () => table.setPageIndex(table.getPageCount() - 1)],
  ];
  return (
    <div className="flex items-center justify-between mt-2 flex-shrink-0 mb-1 px-4">
      <div className="flex items-center gap-2">
        {pages.map(([title, sign, possible, go]) => (
          <Button
            key={title}
            variant="outline"
            size="sm"
            onClick={go}
            disabled={!possible}
            className="h-7 w-7 p-0 text-xs"
            title={title}
          >
            {sign}
          </Button>
        ))}
      </div>
      <div className="flex items-center gap-2">
        <span className="text-xs text-muted-foreground">
          {table.getState().pagination.pageSize === ALL_ROWS
            ? "All rows"
            : `Page ${table.getState().pagination.pageIndex + 1} of ${table.getPageCount() || 1}`}
        </span>
        <select
          value={table.getState().pagination.pageSize}
          onChange={(e) => {
            table.setPageSize(Number(e.target.value));
          }}
          className="text-xs border border-border/40 rounded-md h-7 px-2 bg-background"
          title="Rows per page"
        >
          <option value={ALL_ROWS}>All (scroll)</option>
          {[10, 25, 50, 100, 200, 500, 1000, 5000, 10000].map((pageSize) => (
            <option key={pageSize} value={pageSize}>
              {pageSize} rows
            </option>
          ))}
        </select>
      </div>
    </div>
  );
}
