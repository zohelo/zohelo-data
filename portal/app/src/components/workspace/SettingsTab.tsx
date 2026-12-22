import { useEffect, useState } from "react";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { Settings } from "lucide-react";
import { useTheme } from "@/components/theme/theme-provider";
import { useDuckStore } from "@/store";
import { getSetting, setSetting } from "@/services/persistence/repositories/settingsRepository";
import { DEFAULT_DUCKDB_MEMORY_LIMIT_MB } from "@/store/slices/duckdbSlice";
import {
  clampMaxResultRows,
  MAX_MAX_RESULT_ROWS,
  MIN_MAX_RESULT_ROWS,
} from "@/store/slices/querySlice";
import { toast } from "sonner";

export default function SettingsTab() {
  const { theme, setTheme } = useTheme();
  const currentProfileId = useDuckStore((s) => s.currentProfileId);
  const [memoryLimitMb, setMemoryLimitMb] = useState<number>(DEFAULT_DUCKDB_MEMORY_LIMIT_MB);
  const storedMaxResultRows = useDuckStore((s) => s.maxResultRows);
  const setStoredMaxResultRows = useDuckStore((s) => s.setMaxResultRows);
  // Draft only exists while the field is being edited; until then the input
  // shows the live store value, which arrives asynchronously at boot. Deriving
  // it this way avoids an effect that would sync state on every load.
  const [maxResultRowsDraft, setMaxResultRowsDraft] = useState<number | null>(null);
  const maxResultRows = maxResultRowsDraft ?? storedMaxResultRows;
  const [isSavingPerformance, setIsSavingPerformance] = useState(false);

  useEffect(() => {
    if (!currentProfileId) return;
    let cancelled = false;
    (async () => {
      try {
        const raw = await getSetting(currentProfileId, "duckdb", "memory_limit_mb");
        if (!cancelled && raw) {
          const parsed = Number(JSON.parse(raw));
          if (Number.isFinite(parsed)) {
            setMemoryLimitMb(Math.floor(parsed));
          }
        }
      } catch {
        // ignore — fall back to default
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [currentProfileId]);

  const handleSaveMemoryLimit = async () => {
    if (!currentProfileId) return;
    const clamped = Math.max(256, Math.min(16384, Math.floor(memoryLimitMb || 0)));
    if (clamped !== memoryLimitMb) setMemoryLimitMb(clamped);
    setIsSavingPerformance(true);
    try {
      await setSetting(currentProfileId, "duckdb", "memory_limit_mb", JSON.stringify(clamped));
      toast.success("Memory limit saved. Reload to apply.");
    } catch {
      toast.error("Failed to save memory limit");
    } finally {
      setIsSavingPerformance(false);
    }
  };

  const handleSaveMaxResultRows = async () => {
    const clamped = clampMaxResultRows(maxResultRows || 0);
    setMaxResultRowsDraft(null);
    // Applied immediately — unlike the memory limit, nothing in the engine
    // needs restarting for a JS-side row cap.
    setStoredMaxResultRows(clamped);
    if (!currentProfileId) return;
    setIsSavingPerformance(true);
    try {
      await setSetting(currentProfileId, "duckdb", "max_result_rows", JSON.stringify(clamped));
      toast.success("Row limit saved");
    } catch {
      toast.error("Failed to save row limit");
    } finally {
      setIsSavingPerformance(false);
    }
  };

  const handleThemeChange = async (value: string) => {
    setTheme(value as "dark" | "light" | "system");
    if (currentProfileId) {
      try {
        await setSetting(currentProfileId, "theme", "mode", JSON.stringify(value));
      } catch {
        // Non-critical, theme still applied in-memory
      }
    }
  };

  return (
    <div className="flex flex-col h-full">
      <div className="flex items-center gap-2 px-6 py-3 border-b">
        <Settings className="h-5 w-5" />
        <h2 className="text-lg font-semibold">Settings</h2>
      </div>

      <ScrollArea className="flex-1">
        <div className="max-w-2xl mx-auto p-6">
          <Tabs defaultValue="general">
            <TabsList className="mb-6">
              <TabsTrigger value="general">General</TabsTrigger>
              <TabsTrigger value="performance">Performance</TabsTrigger>
            </TabsList>


            <TabsContent value="performance" className="mt-0 space-y-6">
              <div className="space-y-3">
                <Label htmlFor="memory-limit" className="text-sm font-medium">
                  DuckDB memory limit (MB)
                </Label>
                <div className="flex items-center gap-2">
                  <Input
                    id="memory-limit"
                    type="number"
                    min={256}
                    max={16384}
                    step={256}
                    value={memoryLimitMb}
                    onChange={(e) => setMemoryLimitMb(Number(e.target.value))}
                    className="max-w-[160px]"
                  />
                  <Button
                    size="sm"
                    onClick={handleSaveMemoryLimit}
                    disabled={isSavingPerformance || !currentProfileId}
                  >
                    Save
                  </Button>
                </div>
                <p className="text-xs text-muted-foreground">
                  Caps DuckDB heap usage. Raise this if large sorts or aggregations fail with
                  out-of-memory errors; lower it on memory-constrained devices. Browser WASM
                  practical ceiling is around 4 GB. Changes take effect after reload.
                </p>
              </div>

              <div className="space-y-3">
                <Label htmlFor="max-result-rows" className="text-sm font-medium">
                  Maximum rows per result
                </Label>
                <div className="flex items-center gap-2">
                  <Input
                    id="max-result-rows"
                    type="number"
                    min={MIN_MAX_RESULT_ROWS}
                    max={MAX_MAX_RESULT_ROWS}
                    step={1000}
                    value={maxResultRows}
                    onChange={(e) => setMaxResultRowsDraft(Number(e.target.value))}
                    className="max-w-[160px]"
                  />
                  <Button
                    size="sm"
                    onClick={handleSaveMaxResultRows}
                    disabled={isSavingPerformance}
                  >
                    Save
                  </Button>
                </div>
                <p className="text-xs text-muted-foreground">
                  A query returning more than this stops early and says so, instead of turning
                  millions of rows into JavaScript objects and freezing the tab. Exports to Parquet
                  bypass the limit and always write the complete result.
                </p>
              </div>
            </TabsContent>

            <TabsContent value="general" className="mt-0 space-y-6">
              <div className="space-y-3">
                <Label className="text-sm font-medium">Theme</Label>
                <RadioGroup value={theme} onValueChange={handleThemeChange}>
                  <div className="flex items-center space-x-2">
                    <RadioGroupItem value="dark" id="theme-dark" />
                    <Label htmlFor="theme-dark">Dark</Label>
                  </div>
                  <div className="flex items-center space-x-2">
                    <RadioGroupItem value="light" id="theme-light" />
                    <Label htmlFor="theme-light">Light</Label>
                  </div>
                  <div className="flex items-center space-x-2">
                    <RadioGroupItem value="system" id="theme-system" />
                    <Label htmlFor="theme-system">System</Label>
                  </div>
                </RadioGroup>
              </div>
            </TabsContent>
          </Tabs>
        </div>
      </ScrollArea>

    </div>
  );
}
