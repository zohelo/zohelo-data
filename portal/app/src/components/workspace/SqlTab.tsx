// src/components/workspace/SqlTab.tsx
import React, { useEffect, useState } from "react";
import { useDuckStore } from "@/store";
import SqlEditor from "@/components/editor/SqlEditor";
import { ResizablePanel, ResizablePanelGroup, ResizableHandle } from "@/components/ui/resizable";
import DuckUiTable from "@/components/table/DuckUItable";
import ResultLine from "@/components/table/ResultLine";
import {
  FileX2,
  AlertTriangle,
  Loader2,
} from "lucide-react";
import { Alert, AlertTitle, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Skeleton } from "../ui/skeleton";
import { ErrorBoundary, FallbackProps } from "react-error-boundary";

const TableErrorFallback = ({ error, resetErrorBoundary }: FallbackProps) => (
  <div className="h-full flex items-center justify-center p-4">
    <div className="text-center max-w-md">
      <AlertTriangle className="mx-auto mb-4 text-destructive" size={32} />
      <h3 className="text-sm font-medium mb-2">Failed to render table</h3>
      <p className="text-xs text-muted-foreground mb-4">
        {error instanceof Error ? error.message : "An error occurred while displaying the results."}
      </p>
      <button
        onClick={resetErrorBoundary}
        className="text-xs px-3 py-1.5 bg-primary text-primary-foreground rounded hover:bg-primary/90"
      >
        Try again
      </button>
    </div>
  </div>
);

interface SqlTabProps {
  tabId: string;
}

const SqlTab: React.FC<SqlTabProps> = ({ tabId }) => {
  const tabs = useDuckStore((s) => s.tabs);
  const isExecuting = useDuckStore((s) => !!s.executingTabs[tabId]);
  const progress = useDuckStore((s) => s.queryProgress[tabId]);
  const cancelQuery = useDuckStore((s) => s.cancelQuery);
  const executeQuery = useDuckStore((s) => s.executeQuery);
  const currentTab = tabs.find((tab) => tab.id === tabId);
  const shown = currentTab?.result;
  const sql: string = typeof currentTab?.content === "string" ? currentTab.content : "";
  const [total, setTotal] = useState<number | undefined>(undefined);

  // When the result was cut, count the whole result once. A failed count leaves the total out.
  useEffect(() => {
    setTotal(undefined);
    if (!shown?.truncated) return undefined;
    let current = true;
    executeQuery(`select count(*) as total from (${sql})`)
      .then((counted) => {
        if (current && counted) setTotal(Number(counted.data[0].total));
      })
      .catch((fault: Error) => {
        console.warn("Counting the whole result failed:", fault.message);
      });
    return () => {
      current = false;
    };
  }, [shown, sql, executeQuery]);

  const renderResults = () => {
    if (!currentTab || currentTab.type !== "sql") {
      return null;
    }

    // While the query runs, report what the engine has actually delivered so
    // far. The column headers arrive before the first row, so a long query
    // shows its real shape instead of a placeholder.
    if (isExecuting) {
      const headers = progress?.columns ?? [];
      return (
        <div className="h-full p-4 flex flex-col gap-4">
          <div className="flex items-center justify-between gap-4 flex-wrap">
            <div className="flex items-center gap-2 text-sm text-muted-foreground">
              <Loader2 className="h-4 w-4 animate-spin" />
              <ResultLine running={progress ?? { rows: 0, elapsedMs: 0 }} />
            </div>
            <Button size="sm" variant="outline" onClick={() => cancelQuery(tabId)}>
              Stop
            </Button>
          </div>

          <div className="space-y-4">
            <div className="flex space-x-4">
              {headers.length > 0
                ? headers.slice(0, 15).map((name) => (
                    <div
                      key={name}
                      className="h-4 min-w-24 max-w-48 truncate text-xs font-medium text-muted-foreground"
                      title={name}
                    >
                      {name}
                    </div>
                  ))
                : Array.from({ length: 15 }).map((_, index) => (
                    <Skeleton key={`header-${index}`} className="h-4 w-32" />
                  ))}
            </div>

            <div className="space-y-2">
              {Array.from({ length: 22 }).map((_, rowIndex) => (
                <Skeleton key={`row-${rowIndex}`} className="flex space-x-4">
                  {Array.from({ length: 5 }).map((_, colIndex) => (
                    <div
                      key={`cell-${rowIndex}-${colIndex}`}
                      className="h-5 w-24 rounded-md animate-pulse"
                    />
                  ))}
                </Skeleton>
              ))}
            </div>
          </div>
        </div>
      );
    }

    // Show empty state if no query has been run
    if (!currentTab.result) {
      return (
        <div className="h-full flex items-center justify-center">
          <div className="flex flex-col items-center">
            <FileX2 size={48} className="text-muted-foreground mb-4" />
            <p className="text-sm text-muted-foreground">
              There's no data yet! Run a query to get started.
            </p>
          </div>
        </div>
      );
    }

    // Show error if query failed
    if (currentTab.result.error) {
      return (
        <div className="m-4 space-y-3">
          <Alert variant="destructive">
            <AlertTitle>Query Error</AlertTitle>
            <AlertDescription>{currentTab.result.error}</AlertDescription>
          </Alert>
          <ResultLine result={currentTab.result} />
        </div>
      );
    }

    // A query without rows shows only its line
    if (currentTab.result.rowCount === 0) {
      return (
        <div className="px-4 py-2">
          <ResultLine result={currentTab.result} />
        </div>
      );
    }

    return (
      <div className="h-full flex flex-col">
        <div className="flex-1 min-h-0">
          <ErrorBoundary FallbackComponent={TableErrorFallback}>
            <DuckUiTable data={currentTab.result.data} />
          </ErrorBoundary>
        </div>
        <div className="px-4 py-2">
          <ResultLine result={currentTab.result} total={total} />
        </div>
      </div>
    );
  };

  if (!currentTab || currentTab.type !== "sql") {
    return null;
  }

  return (
    <div className="h-full">
      <ResizablePanelGroup direction="horizontal">
        {/* Main Editor + Results Panel */}
        <ResizablePanel defaultSize={100} minSize={50}>
          <ResizablePanelGroup direction="vertical">
            <ResizablePanel defaultSize={50} minSize={25}>
              <SqlEditor tabId={tabId} title={currentTab.title} />
            </ResizablePanel>
            <ResizableHandle withHandle />
            <ResizablePanel defaultSize={50} minSize={25}>
              {renderResults()}
            </ResizablePanel>
          </ResizablePanelGroup>
        </ResizablePanel>
      </ResizablePanelGroup>
    </div>
  );
};

export default SqlTab;
