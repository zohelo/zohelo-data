/**
 * Discovers and exports portal pages from the folder structure and home workspace.
 */
import type { ComponentType } from "react";
import Home from "@/pages/Home";

export interface PageInfo {
  address: string;
  name: string;
  menu?: number;
}

interface RawModule {
  page?: PageInfo;
  default?: ComponentType;
}

export interface Page extends PageInfo {
  folder: string;
  Component: ComponentType;
}

const globModules = import.meta.glob<RawModule>("../**/page.tsx", { eager: true });

const homePage: Page = {
  address: "/sql",
  name: "SQL",
  menu: 4,
  folder: "pages",
  Component: Home,
};

const allRawPages: Page[] = [homePage];

for (const [path, mod] of Object.entries(globModules)) {
  if (!mod.page || !mod.default) {
    continue;
  }
  const parts = path.split("/");
  parts.pop();
  if (parts[0] === "..") {
    parts.shift();
  }
  const folder = parts.join("/");
  allRawPages.push({
    address: mod.page.address,
    name: mod.page.name,
    menu: mod.page.menu,
    folder,
    Component: mod.default,
  });
}

allRawPages.sort((a: Page, b: Page): number => a.folder.localeCompare(b.folder));

const seenAddresses = new Map<string, string>();
for (const p of allRawPages) {
  if (seenAddresses.has(p.address)) {
    const oldFolder = seenAddresses.get(p.address) ?? "";
    throw new Error(`${p.address} in ${oldFolder} and in ${p.folder}`);
  }
  seenAddresses.set(p.address, p.folder);
}

allRawPages.sort((a: Page, b: Page): number => {
  if (a.menu !== undefined && b.menu !== undefined) {
    if (a.menu !== b.menu) {
      return a.menu - b.menu;
    }
    return a.address.localeCompare(b.address);
  }
  if (a.menu !== undefined) {
    return -1;
  }
  if (b.menu !== undefined) {
    return 1;
  }
  return a.address.localeCompare(b.address);
});

export const pages: Page[] = allRawPages;

export const mainPlaces: Page[] = pages.filter((p: Page): boolean => p.menu !== undefined).slice(0, 4);
