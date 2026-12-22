/**
 * Sidebar Component
 * Minimalist icon-only sidebar with tooltips
 */

import { useState } from "react";
import {
  Home,
  Database,
  Moon,
  Sun,
  HelpCircle,
  Github,
  BookOpen,
  Search,
  History,
  Settings,
  Bookmark,
  Library,
} from "lucide-react";
import { useDuckStore, type EditorTabType } from "@/store";
import { getUiConfig } from "@/lib/appConfig";
import { setSetting } from "@/services/persistence/repositories/settingsRepository";
import { Button } from "@/components/ui/button";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { useTheme } from "@/components/theme/theme-provider";
import { Separator } from "@/components/ui/separator";
import QueryHistory from "../workspace/QueryHistory";
import SavedQueriesPanel from "@/components/saved-queries/SavedQueriesPanel";
import { lazy, Suspense } from "react";
import { Sheet, SheetContent, SheetHeader, SheetTitle } from "@/components/ui/sheet";

// The data catalog (metrics, tables, dimensions) is also loaded on demand.
const CatalogPanel = lazy(() => import("@/components/catalog/CatalogPanel"));
import AppLogo from "@/components/common/AppLogo";

interface SidebarProps {
  isExplorerOpen: boolean;
  onToggleExplorer: () => void;
}

export default function Sidebar({ isExplorerOpen, onToggleExplorer }: SidebarProps) {
  const { theme, setTheme } = useTheme();
  const tabs = useDuckStore((s) => s.tabs);
  const activeTabId = useDuckStore((s) => s.activeTabId);
  const createTab = useDuckStore((s) => s.createTab);
  const setActiveTab = useDuckStore((s) => s.setActiveTab);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [savedQueriesOpen, setSavedQueriesOpen] = useState(false);
  const [catalogOpen, setCatalogOpen] = useState(false);
  const ui = getUiConfig();

  // Helper to open or focus a singleton tab
  const openOrFocusTab = (type: EditorTabType, title: string) => {
    const existing = tabs.find((t) => t.type === type);
    if (existing) {
      setActiveTab(existing.id);
    } else {
      createTab(type, "", title);
    }
  };

  // Check if a tab type is active
  const isTabActive = (type: EditorTabType) => {
    const activeTab = tabs.find((t) => t.id === activeTabId);
    return activeTab?.type === type;
  };

  // Mutual exclusion for right panels
  const openHistory = () => {
    setSavedQueriesOpen(false);
    setHistoryOpen(!historyOpen);
  };

  const openSavedQueries = () => {
    setHistoryOpen(false);
    setSavedQueriesOpen(!savedQueriesOpen);
  };

  return (
    <>
      <nav
        aria-label="Main navigation"
        className="flex flex-col h-full w-16 border-r bg-background shrink-0"
      >
        <div className="flex items-center justify-center w-16 h-10 border-b">
          <AppLogo />
        </div>

        {/* Main Navigation */}
        <div className="flex-1 flex flex-col py-2 gap-1">
          {/* Home */}
          <TooltipProvider>
            <Tooltip>
              <TooltipTrigger asChild>
                <Button
                  variant={isTabActive("home") ? "secondary" : "ghost"}
                  size="icon"
                  className="mx-auto h-9 w-9"
                  onClick={() => openOrFocusTab("home", "Home")}
                  aria-label="Home"
                >
                  <Home className="h-4 w-4" />
                </Button>
              </TooltipTrigger>
              <TooltipContent side="right">Home</TooltipContent>
            </Tooltip>
          </TooltipProvider>

          {/* Explorer Toggle */}
          <TooltipProvider>
            <Tooltip>
              <TooltipTrigger asChild>
                <Button
                  variant={isExplorerOpen ? "secondary" : "ghost"}
                  size="icon"
                  className="mx-auto h-9 w-9"
                  onClick={onToggleExplorer}
                  aria-label={isExplorerOpen ? "Hide Explorer" : "Show Explorer"}
                >
                  <Database className="h-4 w-4" />
                </Button>
              </TooltipTrigger>
              <TooltipContent side="right">
                {isExplorerOpen ? "Hide Explorer" : "Show Explorer"}
              </TooltipContent>
            </Tooltip>
          </TooltipProvider>

          <Separator className="my-2 mx-2" />

          {/* Search */}
          <TooltipProvider>
            <Tooltip>
              <TooltipTrigger asChild>
                <Button
                  variant="ghost"
                  size="icon"
                  className="mx-auto h-9 w-9"
                  onClick={() => {
                    document.dispatchEvent(
                      new KeyboardEvent("keydown", { key: "k", metaKey: true })
                    );
                  }}
                  aria-label="Search"
                >
                  <Search className="h-4 w-4" />
                </Button>
              </TooltipTrigger>
              <TooltipContent side="right">
                Search ({navigator.platform?.includes("Mac") ? "⌘" : "Ctrl+"}K)
              </TooltipContent>
            </Tooltip>
          </TooltipProvider>

          {/* Saved Queries */}
          <TooltipProvider>
            <Tooltip>
              <TooltipTrigger asChild>
                <Button
                  variant={savedQueriesOpen ? "secondary" : "ghost"}
                  size="icon"
                  className="mx-auto h-9 w-9"
                  onClick={openSavedQueries}
                  aria-label="Saved Queries"
                >
                  <Bookmark className="h-4 w-4" />
                </Button>
              </TooltipTrigger>
              <TooltipContent side="right">Saved Queries</TooltipContent>
            </Tooltip>
          </TooltipProvider>

          {/* Data catalog */}
          <TooltipProvider>
            <Tooltip>
              <TooltipTrigger asChild>
                <Button
                  variant={catalogOpen ? "secondary" : "ghost"}
                  size="icon"
                  className="mx-auto h-9 w-9"
                  onClick={() => setCatalogOpen(true)}
                  aria-label="Data catalog"
                >
                  <Library className="h-4 w-4" />
                </Button>
              </TooltipTrigger>
              <TooltipContent side="right">Data catalog</TooltipContent>
            </Tooltip>
          </TooltipProvider>

          {/* Query History */}
          <TooltipProvider>
            <Tooltip>
              <TooltipTrigger asChild>
                <Button
                  variant={historyOpen ? "secondary" : "ghost"}
                  size="icon"
                  className="mx-auto h-9 w-9"
                  onClick={openHistory}
                  aria-label="Query History"
                >
                  <History className="h-4 w-4" />
                </Button>
              </TooltipTrigger>
              <TooltipContent side="right">Query History</TooltipContent>
            </Tooltip>
          </TooltipProvider>
        </div>

        {/* Bottom Actions */}
        <div className="flex flex-col py-2 gap-1 border-t">
          {/* Settings */}
          {!ui.hideSettings && (
            <TooltipProvider>
              <Tooltip>
                <TooltipTrigger asChild>
                  <Button
                    variant={isTabActive("settings") ? "secondary" : "ghost"}
                    size="icon"
                    className="mx-auto h-9 w-9"
                    onClick={() => openOrFocusTab("settings", "Settings")}
                    aria-label="Settings"
                  >
                    <Settings className="h-4 w-4" />
                  </Button>
                </TooltipTrigger>
                <TooltipContent side="right">Settings</TooltipContent>
              </Tooltip>
            </TooltipProvider>
          )}

          {/* Theme Toggle */}
          <TooltipProvider>
            <Tooltip>
              <TooltipTrigger asChild>
                <Button
                  variant="ghost"
                  size="icon"
                  className="mx-auto h-9 w-9"
                  onClick={() => {
                    const newTheme = theme === "dark" ? "light" : "dark";
                    setTheme(newTheme);
                    const profileId = useDuckStore.getState().currentProfileId;
                    if (profileId) {
                      setSetting(profileId, "theme", "mode", JSON.stringify(newTheme)).catch(
                        () => {}
                      );
                    }
                  }}
                  aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
                >
                  {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
                </Button>
              </TooltipTrigger>
              <TooltipContent side="right">
                {theme === "dark" ? "Light Mode" : "Dark Mode"}
              </TooltipContent>
            </Tooltip>
          </TooltipProvider>

          {/* Help Dropdown */}
          <DropdownMenu>
            <TooltipProvider>
              <Tooltip>
                <TooltipTrigger asChild>
                  <DropdownMenuTrigger asChild>
                    <Button
                      variant="ghost"
                      size="icon"
                      className="mx-auto h-9 w-9"
                      aria-label="Help"
                    >
                      <HelpCircle className="h-4 w-4" />
                    </Button>
                  </DropdownMenuTrigger>
                </TooltipTrigger>
                <TooltipContent side="right">Help</TooltipContent>
              </Tooltip>
            </TooltipProvider>
            <DropdownMenuContent side="right" align="end">
              <DropdownMenuItem
                onClick={() => window.open("https://github.com/caioricciuti/duck-ui", "_blank")}
              >
                <Github className="h-4 w-4 mr-2" />
                GitHub
              </DropdownMenuItem>
              <DropdownMenuItem onClick={() => window.open("https://duckui.com", "_blank")}>
                <BookOpen className="h-4 w-4 mr-2" />
                Documentation
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        </div>
      </nav>

      {/* Query History Panel */}
      {historyOpen && (
        <div className="fixed right-0 top-0 h-full w-96 border-l bg-background z-40 shadow-lg">
          <div className="flex items-center justify-between px-4 py-2 border-b">
            <span className="text-sm font-medium">Query History</span>
            <Button
              variant="ghost"
              size="icon"
              className="h-6 w-6"
              onClick={() => setHistoryOpen(false)}
            >
              <span className="sr-only">Close</span>×
            </Button>
          </div>
          <div className="h-[calc(100%-41px)] overflow-auto">
            <QueryHistory isExpanded={true} mode="inline" />
          </div>
        </div>
      )}

      {/* Saved Queries Panel */}
      <Sheet open={catalogOpen} onOpenChange={setCatalogOpen}>
        <SheetContent side="right" className="w-full overflow-hidden p-0 sm:max-w-2xl">
          <SheetHeader className="border-b px-4 py-3">
            <SheetTitle>Data catalog</SheetTitle>
          </SheetHeader>
          <div className="h-[calc(100%-53px)]">
            <Suspense fallback={<div className="p-6 text-sm text-muted-foreground">Loading…</div>}>
              {catalogOpen && <CatalogPanel />}
            </Suspense>
          </div>
        </SheetContent>
      </Sheet>

      {savedQueriesOpen && (
        <div className="fixed right-0 top-0 h-full w-96 border-l bg-background z-40 shadow-lg">
          <SavedQueriesPanel onClose={() => setSavedQueriesOpen(false)} />
        </div>
      )}

    </>
  );
}
