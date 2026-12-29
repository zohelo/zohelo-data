/** The head of the result table, how a column and its cells are drawn. */
import React, { useState } from "react";
import { flexRender, type ColumnDef, type FilterFn, type RowData, type Table } from "@tanstack/react-table";
import { ChevronDown, ChevronUp, ChevronsUpDown } from "lucide-react";
import { formatTimestampUTC } from "@/lib/datetime";
import { textOf } from "./exportFiles";

/** A row of the result. */
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export type DataRow = Record<string, any>;
/** How a value of a column is drawn instead of its text. */
export type ColumnRenderers = Record<string, (value: unknown) => React.ReactNode>;

declare module "@tanstack/react-table" {
  // eslint-disable-next-line @typescript-eslint/no-unused-vars
  interface ColumnMeta<TData extends RowData, TValue> {
    /** The column holds only numbers: they stand to the right. */
    numeric?: boolean;
  }
}

const globalFilterFn: FilterFn<DataRow> = (row, columnId, value) => {
  const cellValue = row.getValue(columnId);
  if (cellValue === null || cellValue === undefined) return false;
  const searchStr = String(cellValue).toLowerCase();
  const filterValue = String(value).toLowerCase();
  return searchStr.includes(filterValue);
};

export const DEFAULT_COLUMN_WIDTH = 150;
const MIN_COLUMN_WIDTH = 50;
const MAX_COLUMN_WIDTH = 1000; // Generous max for "free" resizing
const DEFAULT_MAX_AUTO_WIDTH = 250;
const DEFAULT_MIN_AUTO_WIDTH = 80;
const DEFAULT_SAMPLE_SIZE = 100;
const MAX_DECIMALS = 6; // Most decimals a column of numbers shows

const isNumber = (value: unknown): value is number | bigint =>
  typeof value === "number" || typeof value === "bigint";

/** The decimals one number needs to be shown exactly, at most MAX_DECIMALS. */
const decimalsOf = (value: number | bigint): number => {
  if (typeof value === "bigint") return 0;
  for (let digits = 0; digits < MAX_DECIMALS; digits++) {
    if (Number(value.toFixed(digits)) === value) return digits;
  }
  return MAX_DECIMALS;
};

/** The decimals of every number of a column, or undefined when the column holds other values too. */
const decimalsOfColumn = (data: DataRow[], key: string): number | undefined => {
  const values = data.map((row) => row[key]).filter((value) => value !== null && value !== undefined);
  if (values.length === 0 || !values.every(isNumber)) return undefined;
  return values.reduce<number>((most, value) => Math.max(most, decimalsOf(value)), 0);
};

/** The text of a number with these decimals; a value that would read 0 and is not 0 keeps its own text. */
const numberText = (value: number | bigint, decimals: number): string => {
  if (typeof value === "bigint" && decimals === 0) return value.toString();
  const text = Number(value).toFixed(decimals);
  return Number(text) === 0 && Number(value) !== 0 ? String(value) : text;
};

/** A number as text, with at most MAX_DECIMALS decimals and no zeros at the end. */
const roundedText = (value: number): string => String(Number(value.toFixed(MAX_DECIMALS)));

/** The width of a column that fits its content. */
export const calculateOptimalWidth = (
  data: DataRow[],
  columnKey: string,
  minWidth: number = DEFAULT_MIN_AUTO_WIDTH,
  maxWidth: number = DEFAULT_MAX_AUTO_WIDTH,
  sampleSize: number = DEFAULT_SAMPLE_SIZE
): number => {
  if (!data.length) return DEFAULT_COLUMN_WIDTH;

  // Sample data for performance
  const sample = data.slice(0, Math.min(sampleSize, data.length));

  // Calculate based on content length
  let maxLength = columnKey.length; // Start with header length

  sample.forEach((row) => {
    const value = row[columnKey];
    const strValue = textOf(value);
    maxLength = Math.max(maxLength, strValue.length);
  });

  // Rough estimation: 8px per character + padding
  const estimatedWidth = Math.max(minWidth, Math.min(maxWidth, maxLength * 8 + 20));

  return estimatedWidth;
};

/** The sum, average and count of the numbers in the rows the filter leaves; shown when its button is pressed. */
function ColumnStats({ table, columnKey }: { table: Table<DataRow>; columnKey: string }) {
  const [shown, setShown] = useState(false);
  const values = table
    .getFilteredRowModel()
    .rows.map((row) => row.getValue(columnKey))
    .filter(isNumber);
  const sum = values.reduce<number>((total, value) => total + Number(value), 0);
  const average = values.length === 0 ? "-" : roundedText(sum / values.length);
  return (
    <div className="flex flex-col items-end w-full pb-1">
      <button
        type="button"
        aria-label={`Sum, average and count of ${columnKey}`}
        title={`Sum, average and count of ${columnKey}`}
        className="text-xs px-1 rounded text-muted-foreground hover:bg-muted/50"
        onClick={() => setShown(true)}
      >
        Σ
      </button>
      {shown && (
        <span className="text-xs text-muted-foreground whitespace-nowrap">
          {`sum ${roundedText(sum)}, average ${average}, count ${values.length}`}
        </span>
      )}
    </div>
  );
}

interface ColumnsWanted {
  enabledColumns: Record<string, boolean>;
  columnRenderers?: ColumnRenderers;
  showRowNumbers: boolean;
}

/** The columns of the table for these rows: the numbers of the rows when they are wanted, then every column switched on. */
export function columnsOf(
  data: DataRow[],
  { enabledColumns, columnRenderers, showRowNumbers }: ColumnsWanted
): ColumnDef<DataRow>[] {
  if (!data || !data.length || !data[0]) return [];
  const keys = Object.keys(data[0]);
  const cols: ColumnDef<DataRow>[] = [];

  // Add row numbers column if enabled
  if (showRowNumbers) {
    cols.push({
      id: "__row_number__",
      accessorFn: (_, index) => index + 1,
      minSize: 50,
      maxSize: 70,
      size: 60,
      header: () => (
        <div
          className="h-7 text-xs w-full flex items-center justify-center text-muted-foreground font-medium bg-muted cursor-pointer hover:brightness-95"
          title="Click to select all"
        >
          #
        </div>
      ),
      cell: ({ row }) => (
        <div className="text-xs text-center text-muted-foreground font-mono bg-muted cursor-pointer hover:brightness-95">
          {row.index + 1}
        </div>
      ),
      enableColumnFilter: false,
      enableSorting: false,
      enableResizing: false,
    });
  }

  const dataCols = keys
    .map((key): ColumnDef<DataRow> => {
      const decimals = decimalsOfColumn(data, key);
      return {
        id: key, // Explicit id to avoid TanStack Table misinterpreting numeric keys
        accessorFn: (row) => row[key], // Use accessorFn instead of accessorKey for direct property access
        minSize: MIN_COLUMN_WIDTH,
        maxSize: MAX_COLUMN_WIDTH,
        enableSorting: true,
        meta: { numeric: decimals !== undefined },
        header: ({ column, table }) => (
          <div className="w-full">
            <div
              className={`h-7 text-xs w-full flex items-center pl-0 pr-1 cursor-pointer select-none hover:bg-muted/50 ${
                decimals === undefined ? "justify-between" : "justify-end"
              }`}
              title={`${key} (click to sort)`}
              onClick={() => column.toggleSorting()}
            >
              <span className="truncate">{key}</span>
              <span className="ml-1 flex-shrink-0">
                {column.getIsSorted() === "asc" ? (
                  <ChevronUp className="h-3 w-3" />
                ) : column.getIsSorted() === "desc" ? (
                  <ChevronDown className="h-3 w-3" />
                ) : (
                  <ChevronsUpDown className="h-3 w-3 opacity-30" />
                )}
              </span>
            </div>
            {decimals !== undefined && <ColumnStats table={table} columnKey={key} />}
          </div>
        ),
        cell: ({ row }) => {
          const value = row.getValue(key);
          const titleAttribute = textOf(value);
          let displayValue: React.ReactNode;

          if (columnRenderers && columnRenderers[key] && value !== null && value !== undefined) {
            displayValue = columnRenderers[key](value);
          } else if (value === null || value === undefined) {
            displayValue = <span className="text-neutral-400 italic text-xs opacity-50">null</span>;
          } else if (value instanceof Date) {
            // Timestamps render as UTC "YYYY-MM-DD HH:MM:SS" — what DuckDB stored
            displayValue = formatTimestampUTC(value);
          } else if (decimals !== undefined && isNumber(value)) {
            displayValue = numberText(value, decimals);
          } else if (typeof value === "object" || typeof value === "bigint") {
            // Properly stringify objects and BigInt for display
            const stringifiedValue = textOf(value);
            displayValue = stringifiedValue; // Use plain string for better copy behavior
          } else {
            displayValue = String(value); // Default to string
          }

          return (
            <div
              className={`p-1 px-2 align-middle text-xs overflow-hidden whitespace-nowrap select-text ${
                typeof value === "object" && !(value instanceof Date)
                  ? "font-mono text-blue-500"
                  : ""
              }`}
              title={titleAttribute}
            >
              {displayValue}
            </div>
          );
        },
        enableColumnFilter: false,
        filterFn: globalFilterFn,
      };
    })
    .filter((column) => {
      // Check both accessorKey (old) and id (new) for enabled columns
      const accessorKey = (column as unknown as { accessorKey?: string }).accessorKey;
      const columnId = (column as unknown as { id?: string }).id;
      const keyToCheck = columnId || accessorKey;
      return keyToCheck === undefined || enabledColumns[keyToCheck] !== false;
    });

  return [...cols, ...dataCols];
}

/** The head with sorting and the width of columns. */
export function TableHead({
  table,
  showGridLines,
}: {
  table: Table<DataRow>;
  showGridLines: boolean;
}) {
  return (
    <thead
      className={`sticky top-0 z-10 bg-muted/70 backdrop-blur-sm ${
        showGridLines ? "border-b-2 border-border" : "shadow-sm"
      }`}
    >
      {table.getHeaderGroups().map((headerGroup) => (
        <tr key={headerGroup.id} className="border-b border-border/40">
          {headerGroup.headers.map((header) => (
            <th
              key={header.id}
              className={`py-1 px-0 text-left align-middle font-medium text-muted-foreground whitespace-nowrap text-xs relative select-none ${
                showGridLines ? "border-r border-border/50" : ""
              }`}
              style={{
                width: header.getSize(),
                minWidth: header.column.columnDef.minSize, // From columnDef
                maxWidth: header.column.columnDef.maxSize, // From columnDef
              }}
            >
              <div className="flex items-center justify-between w-full h-full px-2">
                {flexRender(header.column.columnDef.header, header.getContext())}
              </div>
              {header.column.getCanResize() && (
                <div
                  className={`absolute right-0 top-0 h-full w-2 cursor-col-resize select-none touch-none group ${
                    header.column.getIsResizing() ? "bg-primary/20" : ""
                  }`}
                  onMouseDown={header.getResizeHandler()}
                  onTouchStart={header.getResizeHandler()}
                  style={{ userSelect: "none" }}
                >
                  <div
                    className={`w-[1px] h-4/6 my-auto ${
                      header.column.getIsResizing()
                        ? "bg-primary w-[2px]"
                        : "bg-border/60 group-hover:bg-primary/60 group-hover:w-[2px]"
                    }`}
                  />
                </div>
              )}
            </th>
          ))}
        </tr>
      ))}
    </thead>
  );
}
