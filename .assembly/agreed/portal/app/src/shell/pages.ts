/**
 * The pages of the portal (PORT-001). Every folder below src with a file page.tsx is a page:
 *   export const page: PageInfo = { address: "/files", name: "Files", menu: 3 };
 *   export default function Page() { ... }
 * The frame puts <main> around every page, so a page has none of its own.
 * A page of the explorer or the catalogue stands in a folder below, for example src/explorer/list/page.tsx.
 */
import type { ComponentType } from "react";

export interface PageInfo {
  /** The address, as React Router reads it: "/files" or "/tables/:name". */
  address: string;
  name: string;
  /** Place in the menu, the smallest first; left out: not in the menu. */
  menu?: number;
}

export interface Page extends PageInfo {
  /** Folder of the page below src, for example "explorer/list". */
  folder: string;
  Component: ComponentType;
}

/** All pages in the order of the menu, then by address. Throws "/files in files and in old" when two share an address. */
export declare const pages: Page[];

/** The four main places offered on the page of an unknown address. */
export declare const mainPlaces: Page[];
