/** What a press in the tree of the layers does: open a table, a file, a folder or an original file. */
import { useState } from "react";
import { useDuckStore } from "@/store";
import {
  getR2ObjectUrl,
  resolveLayerFolderId,
  type NativeLandingFile,
} from "@/services/lakehouse";
import {
  decodeR2ExplorerTabState,
  encodeR2ExplorerTabState,
  type R2ExplorerCrumb,
} from "@/lib/r2ExplorerTabs";

/** A size as a person reads it. */
export const formatBytes = (bytes: number) => {
  if (bytes < 1024) return `${bytes} B`;
  const units = ["KiB", "MiB", "GiB", "TiB"];
  let value = bytes / 1024;
  let unit = units[0];
  for (let index = 1; value >= 1024 && index < units.length; index += 1) {
    value /= 1024;
    unit = units[index];
  }
  return `${value.toFixed(value >= 10 ? 1 : 2)} ${unit}`;
};

/** The actions of the tree, and what became of the last original file that was asked for. */
export function useLayerActions() {
  const portalAuth = useDuckStore((s) => s.portalAuth);
  const isLakehouseLoading = useDuckStore((s) => s.isLakehouseLoading);
  const selectLakehouseDataset = useDuckStore((s) => s.selectLakehouseDataset);
  const selectLakehouseFile = useDuckStore((s) => s.selectLakehouseFile);
  const createTab = useDuckStore((s) => s.createTab);
  const tabs = useDuckStore((s) => s.tabs);
  const setActiveTab = useDuckStore((s) => s.setActiveTab);
  const executeQuery = useDuckStore((s) => s.executeQuery);
  const [popupBlocked, setPopupBlocked] = useState(false);
  const [unavailableAction, setUnavailableAction] = useState<string | null>(
    null,
  );

  const openPreview = async (target: string | null, title: string) => {
    if (!target) return;
    const sql = `SELECT * FROM ${target} LIMIT 50;`;
    // Keep existing SQL drafts and their results together.
    createTab("sql", sql, title);
    const tabId = useDuckStore.getState().activeTabId;
    if (tabId) await executeQuery(sql, tabId);
  };

  const handleSelectDataset = async (layerName: string, tableName: string) => {
    if (isLakehouseLoading) return;
    const target = await selectLakehouseDataset(layerName, tableName);
    await openPreview(target, `${layerName}/${tableName}`);
  };

  const handleSelectFile = async (
    layerName: string,
    tableName: string,
    fileName: string,
    fileId: string,
  ) => {
    if (isLakehouseLoading) return;
    const target = await selectLakehouseFile(layerName, tableName, fileId);
    await openPreview(target, `${layerName}/${tableName}/${fileName}`);
  };

  const openExplorerTab = (crumbs: R2ExplorerCrumb[], title: string) => {
    const path = crumbs[crumbs.length - 1]?.path ?? "";
    const existing = tabs.find((tab) => {
      if (tab.type !== "explorer") return false;
      const decoded = decodeR2ExplorerTabState(tab.content);
      return (decoded.crumbs[decoded.crumbs.length - 1]?.path ?? "") === path;
    });
    if (existing) {
      setActiveTab(existing.id);
      return;
    }
    createTab("explorer", encodeR2ExplorerTabState(crumbs), title);
  };

  const openLayerExplorer = async (
    layerName: string,
    title: string,
    knownId?: string | null,
  ) => {
    if (!portalAuth.token) return;
    try {
      const id =
        knownId || (await resolveLayerFolderId(layerName, portalAuth.token));
      if (!id) return;
      openExplorerTab([{ id, name: layerName, path: layerName }], title);
    } catch (error) {
      console.error("[R2] Could not open layer explorer:", error);
    }
  };

  const handleNativeAction = async (
    file: NativeLandingFile,
    action: "open" | "download",
  ) => {
    setPopupBlocked(false);
    setUnavailableAction(null);
    const tab = window.open("about:blank", "_blank");
    if (!tab) {
      setPopupBlocked(true);
      return;
    }
    tab.opener = null;
    try {
      if (!portalAuth.token)
        throw new Error("Sign in before reading private R2 data.");
      const url = await getR2ObjectUrl(file.id, portalAuth.token, action);
      tab.location.replace(url);
    } catch (error) {
      tab.close();
      console.error("[R2] File action failed:", error);
      setUnavailableAction(`${file.id}:${action}`);
    }
  };

  return {
    openPreview,
    handleSelectDataset,
    handleSelectFile,
    openExplorerTab,
    openLayerExplorer,
    handleNativeAction,
    popupBlocked,
    unavailableAction,
  };
}
