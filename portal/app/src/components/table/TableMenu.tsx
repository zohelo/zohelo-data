/** What a person can do with the selected cells: the menu of the right mouse button and the sign that counts them. */
import type { ReactNode } from "react";
import { Copy, Download, MoreHorizontal, MousePointer } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { DataRow } from "./TableHead";
import type { Selection } from "./TableRows";

interface EntryProps {
  onChoose: () => void;
  close: () => void;
  children: ReactNode;
}

/** An entry of the menu; it closes the menu. */
const Entry = ({ onChoose, close, children }: EntryProps) => (
  <button
    className="w-full text-left px-3 py-1.5 text-xs hover:bg-accent hover:text-accent-foreground flex items-center gap-2"
    onClick={() => {
      onChoose();
      close();
    }}
  >
    {children}
  </button>
);

/** The menu of the right mouse button. */
export function CellMenu({
  data,
  selection,
  onExport,
}: {
  data: DataRow[];
  selection: Selection;
  onExport: () => void;
}) {
  const {
    selectedCells,
    setSelectedCells,
    contextMenu,
    setContextMenu,
    copySelectedCells,
    selectAllCells,
  } = selection;
  if (!contextMenu) return null;
  const close = () => setContextMenu(null);

  return (
    <div
      // Right-clicking near an edge would otherwise push items off-screen
      // where they can't be clicked. Flip the menu back over the cursor once
      // its real size is known, the way a native context menu does.
      ref={(node) => {
        if (!node) return;
        node.style.left = `${contextMenu.x}px`;
        node.style.top = `${contextMenu.y}px`;
        const rect = node.getBoundingClientRect();
        if (rect.right > window.innerWidth) {
          node.style.left = `${Math.max(4, contextMenu.x - rect.width)}px`;
        }
        if (rect.bottom > window.innerHeight) {
          node.style.top = `${Math.max(4, contextMenu.y - rect.height)}px`;
        }
      }}
      className="context-menu fixed z-20 bg-background border border-border rounded-md shadow-lg py-1 min-w-[160px] max-h-[calc(100vh-8px)] overflow-y-auto"
      style={{ left: contextMenu.x, top: contextMenu.y }}
    >
      <Entry
        close={close}
        onChoose={() => {
          copySelectedCells();
        }}
      >
        <Copy className="h-3 w-3" />
        Copy
      </Entry>
      <Entry
        close={close}
        onChoose={() => {
          selectAllCells();
        }}
      >
        <MousePointer className="h-3 w-3" />
        Select All
      </Entry>
      <Entry
        close={close}
        onChoose={() => {
          // Select row
          if (selectedCells.size > 0) {
            const firstCell = Array.from(selectedCells)[0];
            const rowIndex = parseInt(firstCell.split("::")[0]);
            if (data[0]) {
              const rowCells = new Set<string>();
              Object.keys(data[0]).forEach((key) => {
                if (key !== "__row_number__") {
                  rowCells.add(`${rowIndex}::${key}`);
                }
              });
              setSelectedCells(rowCells);
            }
          }
        }}
      >
        <MoreHorizontal className="h-3 w-3" />
        Select Row
      </Entry>
      <Entry
        close={close}
        onChoose={() => {
          // Select column
          if (selectedCells.size > 0) {
            const firstCell = Array.from(selectedCells)[0];
            const colId = firstCell.split("::")[1];
            if (colId) {
              const colCells = new Set<string>();
              for (let i = 0; i < data.length; i++) {
                colCells.add(`${i}::${colId}`);
              }
              setSelectedCells(colCells);
            }
          }
        }}
      >
        <MoreHorizontal className="h-3 w-3 rotate-90" />
        Select Column
      </Entry>
      <hr className="my-1 border-border" />
      <Entry
        close={close}
        onChoose={() => {
          onExport();
        }}
      >
        <Download className="h-3 w-3" />
        Export...
      </Entry>
    </div>
  );
}

/** How many cells are selected. */
export function SelectionSign({ selection }: { selection: Selection }) {
  const { selectedCells, setSelectedCells } = selection;
  if (selectedCells.size === 0) return null;
  return (
    <div className="flex items-center gap-2 ml-4 px-3 py-1 bg-primary/10 rounded-md border">
      <span className="text-xs text-muted-foreground">
        {selectedCells.size} cell{selectedCells.size !== 1 ? "s" : ""} selected
      </span>
      <Button
        variant="ghost"
        size="sm"
        onClick={() => setSelectedCells(new Set())}
        className="h-6 px-2 text-xs hover:bg-primary/20"
      >
        Clear
      </Button>
    </div>
  );
}
