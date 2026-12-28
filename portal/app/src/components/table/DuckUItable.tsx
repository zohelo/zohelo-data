import React, { useState, useMemo, useEffect, useRef } from "react";
import {
  getCoreRowModel,
  getFilteredRowModel,
  getPaginationRowModel,
  getSortedRowModel,
  useReactTable,
  type ColumnFiltersState,
  type PaginationState,
  type ColumnSizingState,
  type SortingState,
} from "@tanstack/react-table";
import { formatBytes, formatDuration } from "@/lib/utils";
import { Search, Clock, SlidersHorizontal, Grid3X3, BarChart3 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { TooltipProvider } from "@/components/ui/tooltip";
import { CellValueViewer } from "./CellValueViewer";
import { ColumnStatsPanel } from "./ColumnStatsPanel";
import { exportAs } from "./exportFiles";
import {
  calculateOptimalWidth,
  columnsOf,
  DEFAULT_COLUMN_WIDTH,
  TableHead,
  type ColumnRenderers,
  type DataRow,
} from "./TableHead";
import { CellMenu, SelectionSign } from "./TableMenu";
import {
  ALL_ROWS,
  ColumnSelectorPanel,
  ExportMenu,
  Pages,
  SpreadsheetOptionsPanel,
} from "./TablePanels";
import { TableRows, useSelection } from "./TableRows";

// Type for the component props
interface DuckTableProps {
  data: DataRow[];
  executionTime?: number | null;
  responseSize?: number | null;
  initialPageSize?: number;
  columnRenderers?: ColumnRenderers;
  tableHeight?: string | number;
}

const DuckUITable: React.FC<DuckTableProps> = ({
  data = [],
  executionTime,
  responseSize,
  initialPageSize = ALL_ROWS,
  columnRenderers,
  tableHeight = "100%",
}) => {
  const tableContainerRef = useRef<HTMLDivElement>(null);
  const horizontalScrollRef = useRef<HTMLDivElement>(null);

  const [columnFilters, setColumnFilters] = useState<ColumnFiltersState>([]);
  const [globalFilter, setGlobalFilter] = useState("");
  const [globalFilterInput, setGlobalFilterInput] = useState("");

  const [pagination, setPagination] = useState<PaginationState>({
    pageIndex: 0,
    pageSize: initialPageSize,
  });
  const [enabledColumns, setEnabledColumns] = useState<Record<string, boolean>>({});
  const [showColumnSelector, setShowColumnSelector] = useState(false);
  const [columnSizing, setColumnSizing] = useState<ColumnSizingState>({});
  const [userResizedColumns, setUserResizedColumns] = useState<Record<string, number>>({});
  const [columnSelectorFilter, setColumnSelectorFilter] = useState("");
  const [sorting, setSorting] = useState<SortingState>([]);

  // New spreadsheet features
  const [showRowNumbers, setShowRowNumbers] = useState(false);
  const [zebraStripes, setZebraStripes] = useState(true);
  const [showGridLines, setShowGridLines] = useState(false);
  const [showSpreadsheetOptions, setShowSpreadsheetOptions] = useState(false);

  // Cell value viewer state
  const [viewedCell, setViewedCell] = useState<{
    value: unknown;
    columnName: string;
    rowIndex: number;
  } | null>(null);

  // Column stats panel state
  const [showStatsPanel, setShowStatsPanel] = useState(false);
  const [statsPanelMinimized, setStatsPanelMinimized] = useState(false);

  useEffect(() => {
    const handler = setTimeout(() => setGlobalFilter(globalFilterInput), 300);
    return () => clearTimeout(handler);
  }, [globalFilterInput]);

  useEffect(() => {
    if (globalFilter !== globalFilterInput) setGlobalFilterInput(globalFilter);
  }, [globalFilter]);

  // Initialize/Update enabled columns when data changes
  useEffect(() => {
    if (data && data.length > 0 && data[0]) {
      const allKeys = Object.keys(data[0]);
      setEnabledColumns(
        Object.fromEntries(allKeys.map((key) => [key, enabledColumns[key] ?? true]))
      );

      setUserResizedColumns(
        Object.fromEntries(
          allKeys
            .filter((key) => userResizedColumns[key] !== undefined)
            .map((key) => [key, userResizedColumns[key]])
        )
      );
    } else {
      setEnabledColumns({});
      setUserResizedColumns({});
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data]); // Keep enabledColumns and userResizedColumns out to preserve user settings

  // Effect to initialize columnSizing or update it when userResizedColumns change
  useEffect(() => {
    if (data && data.length > 0 && data[0]) {
      const newSizingState: ColumnSizingState = {};
      Object.keys(data[0]).forEach((key) => {
        newSizingState[key] =
          userResizedColumns[key] !== undefined ? userResizedColumns[key] : DEFAULT_COLUMN_WIDTH; // Use default width
      });
      if (JSON.stringify(columnSizing) !== JSON.stringify(newSizingState)) {
        setColumnSizing(newSizingState);
      }
    } else if (Object.keys(columnSizing).length > 0) {
      setColumnSizing({});
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data, userResizedColumns]); // columnSizing itself should not be a direct dependency here to avoid loops

  // Close column selector and options on outside click (Issue #5, #6)
  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      const target = e.target as HTMLElement;

      // Close column selector if clicking outside. The toggle button is
      // excluded — otherwise mousedown closes the panel and the click reopens
      // it, so the menu appears to never close.
      if (
        showColumnSelector &&
        !target.closest(".column-selector-panel") &&
        !target.closest(".column-selector-toggle")
      ) {
        setShowColumnSelector(false);
      }

      // Close spreadsheet options if clicking outside
      if (
        showSpreadsheetOptions &&
        !target.closest(".spreadsheet-options-panel") &&
        !target.closest(".spreadsheet-options-toggle")
      ) {
        setShowSpreadsheetOptions(false);
      }
    };

    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, [showColumnSelector, showSpreadsheetOptions]);

  const columns = useMemo(
    () => columnsOf(data, { enabledColumns, columnRenderers, showRowNumbers }),
    [data, enabledColumns, columnRenderers, showRowNumbers]
  );

  const handleColumnSizeChange = (updater: React.SetStateAction<ColumnSizingState>) => {
    const newSizingFromTable = typeof updater === "function" ? updater(columnSizing) : updater;
    setColumnSizing(newSizingFromTable);
    setUserResizedColumns(newSizingFromTable);
  };

  const table = useReactTable({
    data,
    columns,
    columnResizeMode: "onChange",
    state: {
      columnFilters,
      globalFilter,
      pagination,
      columnSizing,
      sorting,
    },
    onColumnFiltersChange: setColumnFilters,
    onGlobalFilterChange: setGlobalFilter,
    onPaginationChange: setPagination,
    onColumnSizingChange: handleColumnSizeChange,
    onSortingChange: setSorting,
    getCoreRowModel: getCoreRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
    getPaginationRowModel: getPaginationRowModel(),
    getSortedRowModel: getSortedRowModel(),
    enableGlobalFilter: true,
    enableColumnResizing: true,
    enableSorting: true,
    debugTable: false,
  });

  const selection = useSelection(data, table);

  // Auto-size columns when data changes
  useEffect(() => {
    if (data && data.length > 0 && data[0]) {
      const newSizing: ColumnSizingState = {};
      const keys = Object.keys(data[0]);

      keys.forEach((key) => {
        newSizing[key] = calculateOptimalWidth(data, key);
      });

      setColumnSizing(newSizing);
      setUserResizedColumns(newSizing);
    }
  }, [data]); // Trigger when data changes

  /** What the filter leaves, with the columns that are shown. */
  const result = () => {
    const shown = table.getVisibleLeafColumns().map((c) => c.id);
    return {
      rows: table.getFilteredRowModel().rows.map((r) => r.original),
      columns: shown.length > 0 ? shown : Object.keys(data[0]),
    };
  };

  const toggleColumnVisibility = (columnId: string) => {
    setEnabledColumns((prev) => ({ ...prev, [columnId]: !prev[columnId] }));
  };

  const toggleAllColumns = (value: boolean) => {
    if (!data || !data.length || !data[0]) return;
    setEnabledColumns(Object.fromEntries(Object.keys(data[0]).map((key) => [key, value])));
  };

  if (!data || data.length === 0) {
    return (
      <div className="flex justify-center items-center h-32 text-muted-foreground">
        No data available.
      </div>
    );
  }

  return (
    <TooltipProvider>
      <div className="flex flex-col h-full w-full min-w-0 overflow-hidden" ref={tableContainerRef}>
        {/* Top controls area */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between mb-4 gap-2 flex-shrink-0 mt-2 px-2">
          <div className="flex items-center gap-2 flex-1">
            <div className="relative flex-1 max-w-md">
              <Search className="absolute left-2 top-1/2 transform -translate-y-1/2 h-3.5 w-3.5 text-muted-foreground" />
              <Input
                placeholder="Search all columns..."
                value={globalFilterInput}
                onChange={(e) => setGlobalFilterInput(e.target.value)}
                className="pl-8 h-8 text-xs"
              />
            </div>
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                setGlobalFilterInput("");
                table.resetColumnFilters(true);
              }}
              className="h-8 text-xs"
              disabled={!globalFilterInput && !table.getState().columnFilters.length}
            >
              Clear Filters
            </Button>
          </div>
          <div className="hidden md:flex items-center gap-x-4 text-xs text-muted-foreground px-2">
            {executionTime !== null && executionTime !== undefined && (
              <div className="flex items-center gap-1" title="Query execution time">
                <Clock className="h-3 w-3" />
                <span>{formatDuration(executionTime)}</span>
              </div>
            )}
            {responseSize !== null && responseSize !== undefined && (
              <div className="flex items-center" title="Response size">
                <span>{formatBytes(responseSize)}</span>
              </div>
            )}
            <span title="Showing rows count">{data.length.toLocaleString()} rows</span>
          </div>
          <div className="flex items-center gap-2">
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                setShowStatsPanel(!showStatsPanel);
                if (!showStatsPanel) setStatsPanelMinimized(false);
              }}
              className="h-8 text-xs"
              title="Show column statistics"
            >
              <BarChart3 className="h-3.5 w-3.5 mr-1" />
              Stats
            </Button>
            <div className="relative">
              <Button
                variant="outline"
                size="sm"
                onClick={() => setShowColumnSelector((open) => !open)}
                className="h-8 text-xs column-selector-toggle"
                title="Configure visible columns"
              >
                <SlidersHorizontal className="h-3.5 w-3.5 mr-1" />
                Columns
              </Button>
              {showColumnSelector && data?.[0] && (
                <ColumnSelectorPanel
                  columnKeys={Object.keys(data[0])}
                  enabledColumns={enabledColumns}
                  filter={columnSelectorFilter}
                  onFilterChange={setColumnSelectorFilter}
                  onToggleColumn={toggleColumnVisibility}
                  onToggleAll={toggleAllColumns}
                  onClose={() => setShowColumnSelector(false)}
                />
              )}
            </div>
            <div className="relative">
              <Button
                variant="outline"
                size="sm"
                onClick={() => setShowSpreadsheetOptions((open) => !open)}
                className="h-8 text-xs spreadsheet-options-toggle"
                title="Spreadsheet display options"
              >
                <Grid3X3 className="h-3.5 w-3.5 mr-1" />
                View
              </Button>
              {showSpreadsheetOptions && (
                <SpreadsheetOptionsPanel
                  showRowNumbers={showRowNumbers}
                  zebraStripes={zebraStripes}
                  showGridLines={showGridLines}
                  onShowRowNumbers={setShowRowNumbers}
                  onZebraStripes={setZebraStripes}
                  onShowGridLines={setShowGridLines}
                  onClose={() => setShowSpreadsheetOptions(false)}
                />
              )}
            </div>
            {Object.keys(userResizedColumns).length > 0 && (
              <Button
                variant="ghost"
                size="sm"
                onClick={() => setUserResizedColumns({})}
                className="h-8 text-xs"
                title="Reset column widths"
              >
                Reset Size
              </Button>
            )}
            <ExportMenu result={result} />

            <SelectionSign selection={selection} />
          </div>
        </div>

        {/* Main table area */}
        <div
          className={`flex-1 rounded-md bg-card relative overflow-hidden ${
            showGridLines ? "border-2" : "border"
          } border-border`}
        >
          <div
            ref={horizontalScrollRef}
            className="h-full w-full overflow-auto"
            style={{
              height: typeof tableHeight === "string" ? tableHeight : `${tableHeight}px`,
              maxWidth: "100%",
            }}
          >
            <div
              style={{
                width: table.getTotalSize(),
                minWidth: "100%",
                maxWidth: "max-content",
                position: "relative",
              }}
            >
              <table
                className={`w-full border-collapse table-fixed ${
                  showGridLines ? "border-spacing-0" : ""
                }`}
              >
                <TableHead table={table} showGridLines={showGridLines} />
                <TableRows
                  table={table}
                  selection={selection}
                  scroll={horizontalScrollRef}
                  zebraStripes={zebraStripes}
                  showGridLines={showGridLines}
                  onView={setViewedCell}
                />
              </table>
            </div>
          </div>
        </div>

        <Pages table={table} />
        <CellMenu data={data} selection={selection} onExport={() => exportAs("csv", result())} />

        {/* Cell Value Viewer */}
        {viewedCell && (
          <CellValueViewer
            value={viewedCell.value}
            columnName={viewedCell.columnName}
            rowIndex={viewedCell.rowIndex}
            onClose={() => setViewedCell(null)}
          />
        )}

        {/* Column Stats Panel */}
        {showStatsPanel && (
          <ColumnStatsPanel
            data={table.getFilteredRowModel().rows.map((r) => r.original)}
            onClose={() => setShowStatsPanel(false)}
            isMinimized={statsPanelMinimized}
            onToggleMinimize={() => setStatsPanelMinimized(!statsPanelMinimized)}
          />
        )}

        {/* Mobile stats */}
        <div className="md:hidden flex items-center justify-between text-xs text-muted-foreground py-2 border-t border-border/30 mt-2 flex-shrink-0">
          <span>
            {table.getFilteredRowModel().rows.length} of {data.length} rows
          </span>
          <div className="flex items-center gap-x-3">
            {executionTime !== null && executionTime !== undefined && (
              <div className="flex items-center gap-1">
                <Clock className="h-3 w-3" />
                <span>{formatDuration(executionTime)}</span>
              </div>
            )}
            {responseSize !== null && responseSize !== undefined && (
              <div className="flex items-center">
                <span>{formatBytes(responseSize)}</span>
              </div>
            )}
          </div>
        </div>
      </div>
    </TooltipProvider>
  );
};

export default React.memo(DuckUITable);
