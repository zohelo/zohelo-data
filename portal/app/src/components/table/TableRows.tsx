/** The rows of the result table: only those in view, the selection of cells and copying. */
import { useCallback, useEffect, useState, type MouseEvent as Press, type RefObject } from "react";
import { flexRender, type Table } from "@tanstack/react-table";
import { useVirtualizer } from "@tanstack/react-virtual";
import { toast } from "sonner";
import { textOf } from "./exportFiles";
import type { DataRow } from "./TableHead";

type CellPosition = { row: number; col: string };
type ContextMenuPosition = { x: number; y: number };

const NUMBERS = "__row_number__";
const keyOf = (at: CellPosition) => `${at.row}::${at.col}`;
const ROW_HEIGHT = 32; // Must match CSS and cell content height

/** The selected cells ("row::column"), how they are chosen and copied, and where the menu of the right button is open. */
export function useSelection(data: DataRow[], table: Table<DataRow>) {
  const { rows } = table.getRowModel();
  const [selectedCells, setSelectedCells] = useState<Set<string>>(new Set());
  const [lastSelectedCell, setLastSelectedCell] = useState<CellPosition | null>(null);
  const [contextMenu, setContextMenu] = useState<ContextMenuPosition | null>(null);
  // Drag selection state
  const [isDragging, setIsDragging] = useState(false);
  const [dragStart, setDragStart] = useState<CellPosition | null>(null);
  const [dragEnd, setDragEnd] = useState<CellPosition | null>(null);

  // Close the context menu on outside click, but not when the mousedown is ON the menu: it would unmount before the
  // click events of its buttons fire, and every item would appear to do nothing.
  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (contextMenu && !(e.target as HTMLElement).closest(".context-menu")) setContextMenu(null);
    };
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, [contextMenu]);

  // Helper function to create selection range between two points
  const createSelectionRange = (start: CellPosition, end: CellPosition): Set<string> => {
    const selection = new Set<string>();
    if (!data || !data[0]) return selection;

    const columns = Object.keys(data[0]);
    const minRow = Math.min(start.row, end.row);
    const maxRow = Math.max(start.row, end.row);
    const startColIndex = columns.indexOf(start.col);
    const endColIndex = columns.indexOf(end.col);
    const minColIndex = Math.min(startColIndex, endColIndex);
    const maxColIndex = Math.max(startColIndex, endColIndex);

    for (let row = minRow; row <= maxRow && row < data.length; row++) {
      for (let colIdx = minColIndex; colIdx <= maxColIndex && colIdx < columns.length; colIdx++) {
        const col = columns[colIdx];
        if (col !== "__row_number__") {
          selection.add(`${row}::${col}`);
        }
      }
    }

    return selection;
  };

  // Shared by the Ctrl/Cmd+C shortcut and the context menu's Copy item.
  const copySelectedCells = useCallback(() => {
    if (selectedCells.size === 0) return;

    // Get selected cells data organized by row and column
    const cellsByPosition = new Map<string, unknown>();
    const rowIndices = new Set<number>();
    const columnIds = new Set<string>();

    selectedCells.forEach((cellKey) => {
      const [rowStr, colId] = cellKey.split("::");
      const rowIndex = parseInt(rowStr);
      rowIndices.add(rowIndex);
      columnIds.add(colId);

      const row = rows[rowIndex];
      if (row) {
        const cell = row.getAllCells().find((c) => c.column.id === colId);
        if (cell) {
          cellsByPosition.set(cellKey, cell.getValue());
        }
      }
    });

    // Sort rows and columns
    const sortedRows = Array.from(rowIndices).sort((a, b) => a - b);
    const sortedCols = Array.from(columnIds);

    // Build TSV string for Excel/Sheets compatibility
    const tsvRows: string[] = [];
    sortedRows.forEach((rowIndex) => {
      const rowValues: string[] = [];
      sortedCols.forEach((colId) => {
        const cellKey = `${rowIndex}::${colId}`;
        const value = cellsByPosition.get(cellKey);
        if (value !== undefined) {
          const strValue = value === null ? "" : textOf(value);
          rowValues.push(strValue);
        } else if (selectedCells.has(cellKey)) {
          rowValues.push("");
        }
      });
      if (rowValues.length > 0) {
        tsvRows.push(rowValues.join("\t"));
      }
    });

    const tsvContent = tsvRows.join("\n");
    navigator.clipboard.writeText(tsvContent).then(() => {
      toast.success(`Copied ${selectedCells.size} cells to clipboard`);

      // Visual feedback - flash selected cells
      const tempCells = new Set(selectedCells);
      setSelectedCells(new Set());
      setTimeout(() => setSelectedCells(tempCells), 100);
    });
  }, [selectedCells, rows]);

  // Shared by the Ctrl/Cmd+A shortcut and the context menu's Select All item.
  const selectAllCells = useCallback(() => {
    const allCells = new Set<string>();
    rows.forEach((row, rowIndex) => {
      row.getVisibleCells().forEach((cell) => {
        if (cell.column.id !== "__row_number__") {
          allCells.add(`${rowIndex}::${cell.column.id}`);
        }
      });
    });
    setSelectedCells(allCells);
  }, [rows]);

  // Keyboard handlers
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      // Ctrl/Cmd + C to copy selected cells
      if ((e.ctrlKey || e.metaKey) && e.key === "c" && selectedCells.size > 0) {
        e.preventDefault();
        copySelectedCells();
      }

      // Ctrl/Cmd + A to select all
      if ((e.ctrlKey || e.metaKey) && e.key === "a") {
        e.preventDefault();
        selectAllCells();
      }

      // Escape to clear selection
      if (e.key === "Escape") {
        setSelectedCells(new Set());
        setContextMenu(null);
      }
    };

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [selectedCells, copySelectedCells, selectAllCells]);

  // Handle mouse up globally for drag selection
  useEffect(() => {
    const handleMouseUp = () => {
      if (isDragging) {
        setIsDragging(false);
        if (dragEnd) {
          setLastSelectedCell(dragEnd);
        }
      }
    };

    if (isDragging) {
      document.addEventListener("mouseup", handleMouseUp);
      return () => document.removeEventListener("mouseup", handleMouseUp);
    }
  }, [isDragging, dragEnd]);

  /** A press of the left button: with Shift a range, with Ctrl or Cmd one cell more or less, else the start of dragging. */
  const press = (e: Press, at: CellPosition) => {
    if (at.col === NUMBERS || e.button !== 0) return;
    e.preventDefault();
    if (e.shiftKey && lastSelectedCell) {
      setSelectedCells(createSelectionRange(lastSelectedCell, at));
      return;
    }
    setLastSelectedCell(at);
    if (e.ctrlKey || e.metaKey) {
      const others = new Set(selectedCells);
      if (!others.delete(keyOf(at))) others.add(keyOf(at));
      setSelectedCells(others);
      return;
    }
    setSelectedCells(new Set([keyOf(at)]));
    setIsDragging(true);
    setDragStart(at);
    setDragEnd(at);
  };

  const drag = (at: CellPosition) => {
    if (!isDragging || !dragStart || at.col === NUMBERS) return;
    setDragEnd(at);
    setSelectedCells(createSelectionRange(dragStart, at));
  };

  const openMenu = (e: Press, at: CellPosition) => {
    if (at.col === NUMBERS) return;
    e.preventDefault();
    setContextMenu({ x: e.clientX, y: e.clientY });
    if (!selectedCells.has(keyOf(at))) setSelectedCells(new Set([keyOf(at)]));
  };

  return {
    selectedCells,
    setSelectedCells,
    contextMenu,
    setContextMenu,
    isDragging,
    press,
    drag,
    openMenu,
    copySelectedCells,
    selectAllCells,
  };
}

export type Selection = ReturnType<typeof useSelection>;

interface TableRowsProps {
  table: Table<DataRow>;
  selection: Selection;
  /** What scrolls: only the rows that are in view there are drawn. */
  scroll: RefObject<HTMLDivElement | null>;
  zebraStripes: boolean;
  showGridLines: boolean;
  /** A double click on a cell. */
  onView: (cell: { value: unknown; columnName: string; rowIndex: number }) => void;
}

/** The rows in view. */
export function TableRows({
  table,
  selection,
  scroll,
  zebraStripes,
  showGridLines,
  onView,
}: TableRowsProps) {
  const { rows } = table.getRowModel();
  const { selectedCells, isDragging, press, drag, openMenu } = selection;
  const rowVirtualizer = useVirtualizer({
    count: rows.length,
    estimateSize: () => ROW_HEIGHT,
    getScrollElement: () => scroll.current,
    overscan: 10, // Lowered slightly, adjust as needed
  });

  const virtualRows = rowVirtualizer.getVirtualItems();
  const paddingTop = virtualRows.length > 0 ? (virtualRows[0]?.start ?? 0) : 0;
  const paddingBottom =
    virtualRows.length > 0
      ? rowVirtualizer.getTotalSize() - (virtualRows[virtualRows.length - 1]?.end ?? 0)
      : 0;

  return (
    <tbody
      className="bg-card text-card-foreground relative"
      style={{ userSelect: isDragging ? "none" : "auto" }}
    >
      {paddingTop > 0 && (
        <tr style={{ height: `${paddingTop}px` }}>
          <td colSpan={table.getVisibleLeafColumns().length} />
        </tr>
      )}
      {virtualRows.map((virtualRow) => {
        const row = rows[virtualRow.index];
        if (!row) return null;
        return (
          <tr
            key={virtualRow.key}
            data-index={virtualRow.index}
            className={`transition-colors ${
              zebraStripes && virtualRow.index % 2 === 0
                ? "hover:bg-muted/40" // Stronger hover for zebra striped rows
                : "hover:bg-muted/20" // Subtle hover for regular rows
            } ${row.getIsSelected() ? "bg-muted" : ""} ${
              zebraStripes && virtualRow.index % 2 === 0 ? "bg-muted/20" : "bg-background"
            } ${showGridLines ? "border-b border-border/30" : ""}`}
            style={{ height: `${ROW_HEIGHT}px` }} // Use fixed ROW_HEIGHT
          >
            {row.getVisibleCells().map((cell) => {
              const at = { row: virtualRow.index, col: cell.column.id };
              const isSelected = selectedCells.has(keyOf(at));

              return (
                <td
                  key={cell.id}
                  className={`align-middle overflow-hidden relative ${
                    cell.column.columnDef.meta?.numeric ? "text-right" : ""
                  } ${
                    showGridLines ? "border-r border-border/30" : ""
                  } ${isSelected ? "bg-primary/20 ring-1 ring-primary/30" : ""} ${
                    isDragging ? "cursor-crosshair" : "cursor-cell"
                  }`}
                  style={{
                    width: cell.column.getSize(),
                    minWidth: cell.column.columnDef.minSize,
                    maxWidth: cell.column.columnDef.maxSize,
                  }}
                  onMouseDown={(e) => press(e, at)}
                  onMouseEnter={() => drag(at)}
                  onContextMenu={(e) => openMenu(e, at)}
                  onDoubleClick={() => {
                    if (cell.column.id !== "__row_number__") {
                      const cellValue = cell.getValue();
                      onView({
                        value: cellValue,
                        columnName: cell.column.id,
                        rowIndex: virtualRow.index,
                      });
                    }
                  }}
                >
                  {flexRender(cell.column.columnDef.cell, cell.getContext())}
                </td>
              );
            })}
          </tr>
        );
      })}
      {paddingBottom > 0 && (
        <tr style={{ height: `${paddingBottom}px` }}>
          <td colSpan={table.getVisibleFlatColumns().length} />
        </tr>
      )}
      {rows.length === 0 && (
        <tr>
          <td
            colSpan={table.getAllLeafColumns().length || 1}
            className="h-24 text-center text-muted-foreground"
          >
            No results match your filters.
          </td>
        </tr>
      )}
    </tbody>
  );
}
