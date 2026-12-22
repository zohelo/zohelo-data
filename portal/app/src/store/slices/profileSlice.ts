import { StateCreator } from "zustand";
import type { DuckStoreState, ProfileSlice } from "../types";
import { updateLastActive } from "@/services/persistence/repositories/profileRepository";
import { getHistory } from "@/services/persistence/repositories/queryHistoryRepository";
import { loadWorkspace } from "@/services/persistence/repositories/workspaceRepository";
import { getSettingsByCategory } from "@/services/persistence/repositories/settingsRepository";
import type { EditorTab, QueryHistoryItem } from "../types";

/**
 * The portal has no user-facing profiles. One local record still keys the
 * browser storage (workspace, history, settings, saved queries).
 */
export const createProfileSlice: StateCreator<
  DuckStoreState,
  [["zustand/devtools", never]],
  [],
  ProfileSlice
> = (set, get) => ({
  currentProfileId: null,
  isProfileLoaded: false,
  savedQueriesVersion: 0,

  bumpSavedQueriesVersion: () => set({ savedQueriesVersion: get().savedQueriesVersion + 1 }),

  loadProfile: async (profileId) => {
    // Load workspace state
    const workspace = await loadWorkspace(profileId);
    if (workspace) {
      try {
        // Tab types that no longer exist (the old Brain settings tab) are
        // dropped rather than rendered as a mystery blank.
        const validTypes = new Set(["sql", "home", "settings", "review", "explorer"]);
        const tabs = (JSON.parse(workspace.tabs) as EditorTab[])
          .filter((tab) => validTypes.has(tab.type))
          .map((tab) => ({
            ...tab,
            title: tab.type === "review" ? "Saved project input" : tab.title,
          }));
        set({
          tabs: tabs.length > 0 ? tabs : [{ id: "home", title: "Home", type: "home", content: "" }],
          activeTabId: workspace.active_tab_id ?? tabs[0]?.id ?? "home",
          currentDatabase: workspace.current_database ?? "memory",
        });
      } catch {
        // Invalid workspace JSON, use defaults
      }
    }

    // Load query history
    const history = await getHistory(profileId, 100);
    if (history.length > 0) {
      const queryHistory: QueryHistoryItem[] = history.map((h) => ({
        id: h.id,
        query: h.sql_text,
        timestamp: new Date(h.executed_at),
        ...(h.error ? { error: h.error } : {}),
      }));
      set({ queryHistory });
    }

    // Load theme setting
    const themeSettings = await getSettingsByCategory(profileId, "theme");
    if (themeSettings.mode) {
      try {
        const theme = JSON.parse(themeSettings.mode);
        localStorage.setItem("vite-ui-theme", theme);
      } catch {
        // Invalid theme value
      }
    }

    await updateLastActive(profileId);

    set({ currentProfileId: profileId, isProfileLoaded: true });
  },
});
