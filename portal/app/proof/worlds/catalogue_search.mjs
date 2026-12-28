/*
What the checks of CAT-006 and its other parts build: the given data and how a page is read.

Written by the architect before the code; it holds no case itself.
*/

import { mount, once, plain } from "../browser.mjs";

export const RATE = { kind: "kpi", name: "unemployment_rate", name_en: "Registered unemployment rate", name_pl: "Stopa bezrobocia rejestrowanego", unit: "%", state: "good" };
export const many = (count, make) => Array.from({ length: count }, (_, i) => make(i + 1));
export const table = (name, more = {}) => ({ kind: "table", name, name_en: name, name_pl: name, state: "good", ...more });
export const column = (name, more = {}) => ({ kind: "column", name, table: name.split(".").slice(0, 2).join("."), name_en: name.split(".").pop(), name_pl: name.split(".").pop(), ...more });

// 14 entries about unemployment, the KPIs not first; 51 tables of Gold.
export const LIST = [
  { kind: "source", name: "mrpips", name_en: "Unemployment (MRPiPS)", name_pl: "Bezrobocie (MRPiPS)", publisher: "Ministry of Family", state: "late" },
  column("bronze.mrpips.stopa_bezrobocia", { state: "late" }),
  ...many(3, (i) => column(`silver.mrpips.bezrobotni_${i}`)),
  { kind: "dimension", name: "labour_status", name_en: "Labour status", name_pl: "Status na rynku pracy", description: "Pracujący, bezrobotny, bierny" },
  table("gold.fact_labour_market_monthly", { description: "Praca i bezrobocie", row: "one measure, area and month" }),
  table("silver.mrpips", { description: "Bezrobocie w powiatach", state: "on hold" }),
  table("gold_stage.bezrobocie"),
  ...many(3, (i) => ({ kind: "measure", name: `gus:B${i}:pct`, name_en: `Unemployed ${i}`, name_pl: `Bezrobotni ${i}`, unit: "persons" })),
  { kind: "kpi", name: "wages", name_en: "Wages", name_pl: "Płaca", description: "Bez osób bezrobotnych" },
  RATE,
  { kind: "kpi", name: "debt", name_en: "Public debt", name_pl: "Zadłużenie sektora publicznego", unit: "mln zł" },
  { kind: "measure", name: "nbp:ref", name_en: "Reference rate" },
  ...many(50, (i) => table(`gold.t${i}`)),
  ...many(5, (i) => column(`gold.t1.c${i}`)),
];

export const pagesOf = (...addresses) => `export const mainPlaces = []; export const pages = ${JSON.stringify(addresses.map((address) => ({ address, name: address, folder: "x" })))};`;
export const answers = (list) => (path) => path === "/api/catalogue" ? Response.json({ made: "2026-12-27T03:42:00Z", entries: list, steps: [] }) : undefined;
export const first = once(() => mount({ page: "src/catalogue/search/page.tsx", visit: "/search", answers: answers(LIST), standIns: { "shell/pages.ts": pagesOf("/table/:name", "/source/:name", "/explorer/m/:measure") } }));
export const visit = async (more = {}) => (await first()).again(more);
export const field = ({ page }) => page.getByRole("searchbox", { name: "Find a measure, table or source" });
export const number = async (screen, words) => {
  await screen.page.getByRole("status").filter({ hasText: words }).waitFor().catch(() => undefined);
  return plain(await screen.page.getByRole("status").last().innerText());
};
export const results = ({ page }) => page.getByRole("list", { name: "Results" }).getByRole("listitem");
export const kind = ({ page }, name) => page.getByRole("group", { name: "Kind" }).getByRole("button", { name });
export const kinds = async ({ page }) => (await page.getByRole("group", { name: "Kind" }).getByRole("button").allInnerTexts()).map(plain);
export const type = async (text, more) => {
  const screen = await visit(more);
  await field(screen).pressSequentially(text);
  return screen;
};
export const search = once(() => type("bezrob"));

export const names = async (text, more) => {
  const screen = await type(text, more);
  await number(screen, /result/);
  return (await results(screen).getByRole("link").allInnerTexts()).map(plain);
};
