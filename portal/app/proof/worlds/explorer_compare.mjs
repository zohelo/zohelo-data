/*
What the checks of EXPL-012 and its other parts build: the given data and how a page is read.

Written by the architect before the code; it holds no case itself.
*/

import { once } from "../browser.mjs";
import { explorer } from "../explorer.mjs";

export const values = { "gus:POP|PL|2025": [37.49, ""], "eurostat:POP|PL|2025": [37.6, ""], "gus:POP|PL|2024": [37.5, ""], "eurostat:POP|PL|2024": [37.5, ""] };
export const first = once(() => explorer("compare/page", { visit: "/explorer/compare/population" }));
export const visit = async (id = "population", special = { values }) => (await first()).again({ visit: `/explorer/compare/${id}`, special });
export const definitions = (screen) => screen.page.getByRole("region", { name: "Definitions" }).getByRole("article");
export const table = once(() => explorer("table/page", { visit: "/explorer/m/population" }));
