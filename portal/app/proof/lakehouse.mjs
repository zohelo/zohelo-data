/*
What the checks of the lakehouse tree share: a small lakehouse, the whole portal opened on it, and the actions of the tree.
It stands directly in the folder proof, so it is a tool and no check.

  LAKE, LANDING      the files of the layers and the original files
  storage(more)      the files of the lakehouse with the list that the portal reads; `more` adds files to it
  workspace(how)     the workspace with the tree, once the engine runs and the list is read
  layer(screen, name), entries(screen, name), rows(screen), sources(screen)
  differences(screen, names)     does the actions of the tree and compares them with those of 27 December 2026
*/
import { fileList, plain, portal } from "./browser.mjs";

export const LAKE = {
  "02_bronze/nbp_rates/part-1.csv": "day,rate\n2026-12-23,4.25\n2026-12-24,4.26\n",
  "02_bronze/nbp_rates/part-2.csv": "day,rate\n2026-12-25,4.27\n",
  "03_silver/bdl_values/data.csv": "unit,value\n0201011,12\n",
  "03_silver/nbp_rates/data.csv": "day,rate\n2026-12-24,4.26\n",
  "04_gold/dim_area/data.csv": "area,name\nPL,Poland\nDE,Germany\n",
  "04_gold/fact_prices/data.csv": "month,value\n2026-11-01,102.4\n",
  "05_archive/old_rates/data.csv": "day,rate\n2020-01-02,3.80\n",
};
export const LANDING = {
  "01_landing/gus_bdl/2026-12-01/values.csv": "unit,value\n0201011,12\n0201022,13\n",
  "01_landing/gus_bdl/2026-12-01/notes.pdf": "%PDF-1.4",
  "01_landing/nbp/rates.csv": "day,rate\n2026-12-24,4.26\n",
};
export const LAYERS = ["02_bronze", "03_silver", "04_gold", "05_archive"];

export const storage = (more = {}) => fileList({ ...LAKE, ...more }, LANDING);

/** The workspace with the tree, once the engine runs and the list is read. `screen.fresh()` gives another visit. */
export async function workspace(how = {}) {
  const first = await portal({ files: storage(), landing: LANDING, visit: "/sql", ...how });
  return Object.assign(await ready(first), { fresh: async (other) => ready(await first.again(other)) });
}
async function ready(screen) {
  screen.page.setDefaultTimeout(15000);
  await screen.page.getByRole("button", { name: /(Collapse|Expand) 05_archive/ }).waitFor();
  await screen.page.getByText("GUS BDL", { exact: true }).first().waitFor();
  await screen.page.waitForLoadState("networkidle");
  return screen;
}

/** The part of the tree that belongs to a layer. */
export const layer = (screen, name) =>
  screen.page.getByRole("button", { name: new RegExp(`^(Collapse|Expand) ${name}$`) }).locator("xpath=ancestor::*[.//*[normalize-space(text())!='']][1]/..");

/** Presses until the sign of it is there: while it reads the list, the tree lets a press go by. */
async function press(target, sign) {
  for (let i = 0; i < 6; i++) {
    if (await sign.isVisible()) return;
    await target.click();
    try {
      return await sign.waitFor({ timeout: 2500 });
    } catch {
      // the next press
    }
  }
  await sign.waitFor();
}

/** Opens a layer of the tree and gives the names of its tables. */
export async function entries(screen, name) {
  const { page } = screen;
  await press(page.getByRole("button", { name: `Expand ${name}`, exact: true }), page.getByRole("button", { name: `Collapse ${name}`, exact: true }));
  await page.waitForFunction(() => !document.querySelector("[class*=animate-spin]"));
  const tables = layer(screen, name).getByRole("button", { name: /^Actions for / });
  await tables.first().waitFor();
  await page.waitForLoadState("networkidle");
  await page.waitForFunction(() => !document.querySelector("[class*=animate-spin]"));
  return (await tables.evaluateAll((all) => all.map((b) => b.getAttribute("aria-label").replace("Actions for ", ""))));
}

/** Cells of the result that is shown, after it has come. */
export async function rows(screen) {
  await screen.page.locator("tbody tr[data-index] td").first().waitFor();
  return screen.page.locator("tbody tr[data-index]").evaluateAll((all) => all.map((tr) => [...tr.cells].map((td) => td.innerText.trim())));
}

/** The names under Landing. */
export const sources = async (screen) =>
  (await screen.page.getByRole("region", { name: "Landing" }).getByRole("button", { name: /^(Expand|Collapse) (?!Landing)/ }).evaluateAll((all) => all.map((b) => b.getAttribute("aria-label").replace(/^\w+ /, "")))).map(plain);

const editor = ({ page }) => page.locator(".view-lines:visible").last();
const query = async (screen) => plain((await editor(screen).innerText()).replace(/\n/g, " "));
const button = ({ page }, name) => page.getByRole("button", { name, exact: true });
const opens = async (screen, path) => {
  for (const name of path) await button(screen, `Expand ${name}`).click();
};
/** Looks until the text is what is wanted or 15 seconds are over. */
const until = async (screen, words) => {
  await screen.page.waitForFunction((w) => document.body.innerText.replace(/[\s\u00a0\u202f]+/g, " ").includes(w), words);
  return true;
};
const menu = async (screen, table, entry) => {
  await button(screen, `Actions for ${table}`).click();
  await screen.page.getByRole("menuitem", { name: entry, exact: true }).click();
};

/** The actions of the tree. Each starts on a fresh workspace and gives what comes of it. */
export const ACTIONS = {
  "opens the layers": async (screen) => {
    const found = {};
    for (const name of LAYERS) found[name] = await entries(screen, name);
    return found;
  },
  "shows the files of a table and the rows of one file": async (screen) => {
    await entries(screen, "02_bronze");
    await press(layer(screen, "02_bronze").locator("[draggable=true] button").first(), screen.page.getByText("part-1.csv", { exact: true }));
    await press(screen.page.getByText("part-2.csv", { exact: true }), editor(screen));
    return { rows: await rows(screen), query: await query(screen) };
  },
  "shows the rows of a table": async (screen) => {
    await entries(screen, "04_gold");
    await press(screen.page.getByTitle(/^dim_area · SQL/), editor(screen));
    return { rows: await rows(screen), query: await query(screen) };
  },
  "starts a query from the menu of a table": async (screen) => {
    await entries(screen, "03_silver");
    await menu(screen, "bdl_values", "Query as SELECT");
    await editor(screen).waitFor();
    return query(screen);
  },
  "copies the name of a table": async (screen) => {
    await entries(screen, "03_silver");
    await menu(screen, "bdl_values", "Copy quoted name");
    await screen.page.waitForTimeout(300);
    return screen.page.evaluate(() => navigator.clipboard.readText());
  },
  "opens the original files and copies a path": async (screen) => {
    await opens(screen, ["gus_bdl", "2026-12-01"]);
    await button(screen, "Actions for values.csv").click();
    await button(screen, "Copy path").click();
    const path = await screen.page.evaluate(() => navigator.clipboard.readText());
    await button(screen, "Actions for values.csv").click();
    await button(screen, "Actions for notes.pdf").click();
    return [path, await until(screen, "Preview unavailable for this file.")];
  },
  "shows an original file as a table": async (screen) => {
    await opens(screen, ["gus_bdl", "2026-12-01"]);
    await button(screen, "Actions for values.csv").click();
    await button(screen, "Preview in SQL").click();
    return rows(screen);
  },
  "lists the original files of a source as a table": async (screen) => {
    await button(screen, "Actions for gus_bdl").click();
    await button(screen, "Query file metadata").click();
    return (await rows(screen)).map((cells) => cells.filter((c) => /^(gus_bdl|2026-12-01|values|notes|\d+$)/.test(c))).sort();
  },
};

/** What the actions gave on 27 December 2026, before any of the files of the tree was divided. */
export const BEFORE = {
  "opens the layers": { "02_bronze": ["nbp_rates"], "03_silver": ["bdl_values", "nbp_rates"], "04_gold": ["dim_area", "fact_prices"], "05_archive": ["old_rates"] },
  "shows the files of a table and the rows of one file": { rows: [["2026-12-25", "4.27"]], query: 'SELECT * FROM "02_bronze"."nbp_rates__file_r2o-317a7d278079f5c591bf7e65d501345620a5eaf6" LIMIT 50;' },
  "shows the rows of a table": { rows: [["PL", "Poland"], ["DE", "Germany"]], query: 'SELECT * FROM "04_gold"."dim_area" LIMIT 50;' },
  "starts a query from the menu of a table": '-- First 100 rows, total not known SELECT * FROM "03_silver"."bdl_values" LIMIT 100;',
  "copies the name of a table": '"03_silver"."bdl_values"',
  "opens the original files and copies a path": ["01_landing/gus_bdl/2026-12-01/values.csv", true],
  "shows an original file as a table": [["0201011", "12"], ["0201022", "13"]],
  "lists the original files of a source as a table": [["gus_bdl", "2026-12-01/notes.pdf", "notes.pdf", "8"], ["gus_bdl", "2026-12-01/values.csv", "values.csv", "33"]],
};

/** Does the actions and gives those with another result than before: "8 actions, 0 differences". */
export async function differences(screen, names = Object.keys(ACTIONS)) {
  const found = {};
  const act = async (name) => {
    try {
      found[name] = await ACTIONS[name](await screen.fresh());
    } catch (error) {
      found[name] = `broke: ${error.message.split("\n")[0]}`;
    }
  };
  const line = names.filter((n) => n.includes("copies"));
  const rest = names.filter((n) => !n.includes("copies"));
  // One clipboard for all visits, so the actions that copy follow one another.
  await Promise.all([
    (async () => { for (const n of line) await act(n); })(),
    ...[0, 1].map(async (lane) => { for (const n of rest.filter((_, i) => i % 2 === lane)) await act(n); }),
  ]);
  const other = names.filter((n) => JSON.stringify(found[n]) !== JSON.stringify(BEFORE[n])).map((n) => ({ [n]: found[n] }));
  return [`${names.length} actions, ${other.length} differences`, ...other];
}
