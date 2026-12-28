/*
What the checks of EXPL-004 and its other parts build: the given data and how a page is read.

Written by the architect before the code; it holds no case itself.
*/

import { mount, once, plain } from "../browser.mjs";
import { line, LINES } from "../explorer.mjs";

export const LIST = "06_published/portal/v1/measures.json";
export const labour = Array.from({ length: 37 }, (_, n) => line(`work:${n}`, { name_en: `Work ${String(n).padStart(2, "0")}`, subject: "labour", areas: ["country", "voivodeship", "county"] }));
export const other = Array.from({ length: 30 }, (_, n) => line(`other:${n}`, { name_en: `Other ${n}`, subject: n % 2 ? "labour" : "prices", areas: n % 2 ? ["country"] : ["country", "county"], publisher: "Eurostat", frequency: "M", firstYear: 2015, lastYear: 2020 }));
export const lines = [...LINES, ...labour, ...other];
export const first = once(() => mount({ page: "src/explorer/list/page.tsx", visit: "/explorer", files: { [LIST]: { made: "2026-12-27T03:42:00Z", measures: lines } } }));
export const visit = async (how) => (await first()).again(how);
export const choose = (screen, name, option) => screen.page.getByLabel(name, { exact: true }).selectOption({ label: option });
export const items = (screen) => screen.page.getByRole("list", { name: "Measures" }).getByRole("listitem");
export const shown = async (screen) => (await items(screen).allInnerTexts()).map(plain);
export const count = (screen) => async () => plain(await screen.page.getByRole("status").innerText());
