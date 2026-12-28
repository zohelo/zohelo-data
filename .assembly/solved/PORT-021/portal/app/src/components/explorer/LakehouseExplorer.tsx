/**
 * Cloudflare R2 Lakehouse Explorer Component
 * Integrates Medallion Architecture (landing, bronze, silver, gold, archive)
 * with DuckDB-WASM in-browser execution.
 */
import { RefreshCw, LogIn, Layers } from "lucide-react";
import { useDuckStore } from "@/store";
import { Button } from "@/components/ui/button";
import { LandingFiles } from "./LandingFiles";
import { LayerTree } from "./LayerTree";

interface LakehouseExplorerProps {
  onSqlAction?: () => void;
}
export default function LakehouseExplorer({
  onSqlAction,
}: LakehouseExplorerProps) {
  const portalAuth = useDuckStore((s) => s.portalAuth);
  const isLakehouseLoading = useDuckStore((s) => s.isLakehouseLoading);
  const signIn = useDuckStore((s) => s.signIn);
  const refreshLakehouseCatalog = useDuckStore(
    (s) => s.refreshLakehouseCatalog,
  );

  return (
    <div className="flex flex-col h-full bg-card text-card-foreground border-b pb-2">
      {/* Lakehouse Header */}
      <div className="flex items-center justify-between px-3 py-2 border-b bg-muted/40">
        <div className="flex items-center gap-2">
          <Layers className="h-4 w-4 text-amber-500" />
          <span className="text-xs font-semibold uppercase tracking-wider">
            Lakehouse (Cloudflare R2)
          </span>
        </div>

        <div className="flex items-center gap-1">
          {/* Refresh button */}
          <Button
            variant="ghost"
            size="icon"
            className="h-7 w-7"
            onClick={() => refreshLakehouseCatalog().catch(() => undefined)}
            disabled={isLakehouseLoading}
            title="Refresh Cloudflare R2 lakehouse"
          >
            <RefreshCw
              className={`h-3.5 w-3.5 ${isLakehouseLoading ? "animate-spin text-amber-500" : ""}`}
            />
          </Button>

          {/* Sign-in is the Cloudflare Access session; shown only after an expired or refused call. */}
          {!portalAuth.isAuthenticated && (
            <Button
              variant="outline"
              size="sm"
              className="h-7 text-[11px] px-2 border-amber-500/40 text-amber-500 hover:bg-amber-500/10 gap-1"
              onClick={() => signIn()}
              disabled={isLakehouseLoading}
            >
              <LogIn className="h-3 w-3" />
              Sign in again
            </Button>
          )}
        </div>
      </div>

      {/* Lakehouse Medallion Layers Tree */}
      <div className="flex-1 overflow-y-auto px-2 py-1 space-y-0.5 text-xs">
        <LandingFiles onSqlAction={onSqlAction} />
        <LayerTree onSqlAction={onSqlAction} />
      </div>
    </div>
  );
}
