/*
Scenario check of EXPL-015: Polish and English.

Written by the architect before the code. The parts:

  src/explorer/language/words.ts     every text of the explorer in both languages, by the English text:  export function useWords(): { language: "en" | "pl"; say(text: string, values?: Record<string, string>): string;
                                     nameOf(thing: { name_en: string; name_pl: string }): string }. An English text without a Polish one is an error of the type check: Record<keyof typeof EN, string>.
      nameOf      in English name_en, or name_pl + " (PL)" when it is empty; in Polish name_pl, or name_en + " (EN)"
      numbers     in Polish with a decimal comma and a narrow space between groups of three
  src/explorer/language/Switch.tsx   <div role="group" aria-label="Language"> with the buttons "English" and "Polski", the chosen one with aria-pressed="true". The choice is kept in localStorage "explorer-language"; without one
                                     the explorer is English. All pages follow at once, without a new load of values; the address stays.
  src/explorer/Frame.tsx             has the switch, and gives its content lang="pl" or lang="en".
  Polish words that this check looks for: Find a measure: Znajdź wskaźnik; What to show: Co pokazać; Show: Pokaż; Areas: Obszary; Definitions: Definicje; Difference: Różnica;
      The list could not be loaded: Nie udało się wczytać listy.
*/
import { barriers, Cases, once, plain } from "../browser.mjs";
import { area, explorer, grid, lake, line, LINES, loads, POLAND, soon } from "../explorer.mjs";

const PROVES = ["portal/app/src/explorer/language/Switch.tsx", "portal/app/src/explorer/language/words.ts", "portal/app/src/explorer/Frame.tsx"];

const cases = new Cases();
const page = { list: once(() => explorer("list/page", { visit: "/explorer" })), table: once(() => explorer("table/page", { visit: "/explorer/m/population" })), compare: once(() => explorer("compare/page", { visit: "/explorer/compare/population" })) };
const press = (screen, name) => screen.page.getByRole("group", { name: /Language|Język/ }).getByRole("button", { name, exact: true }).click();
const title = async (screen) => plain(await screen.page.getByRole("heading", { level: 1 }).innerText());
/** Opens a page in Polish. */
const polish = async (name, how) => {
  const screen = await (await page[name]()).again(how);
  await screen.page.getByRole("heading", { level: 1 }).waitFor();
  await press(screen, "Polski");
  return screen;
};

await cases.same("S-EXPL-015-1", "Ludność => Population, same table", async () => {
  const screen = await polish("table", { special: { values: { "population|PL|2025": [1234.5, ""] } } });
  const [before, old] = [await soon(() => title(screen), "Ludność"), await grid(screen)];
  const words = plain(await screen.page.locator("main").innerText());
  await press(screen, "English");
  const [after, now] = [await soon(() => title(screen), "Population"), await grid(screen)];
  const size = (g) => `${g.rows.length} x ${g.rows[0].cells.length}`;
  return [`${before} => ${after}, ${size(old) === size(now) ? "same table" : "another table"}`, words.includes("Co pokazać"), words.includes("Pokaż"), old.rows[0].heads.at(-1), old.rows[0].cells[9], now.rows[0].cells[9], (await loads(screen)).length];
}, ["Ludność => Population, same table", true, true, "Polska", "1 234,5", "1,234.5", 1]);
await cases.same("S-EXPL-015-1", "no English word stays in Polish, also when something fails", async () => {
  const left = [];
  for (const [name, how] of [["list", {}], ["table", {}], ["compare", {}], ["list", { answers: (path) => (path.startsWith("/api/") ? Response.json({ error: "x" }, { status: 503 }) : undefined) }], ["table", { special: { failed: ["population"] } }]]) {
    const screen = await polish(name, how);
    await screen.page.waitForTimeout(300);
    // "Polski", "English" and the name of the publisher stay
    const text = await screen.page.locator("main").innerText();
    left.push(...(text.match(/\b(the|Show|Find|Areas|Periods|Rows|Columns|Year|Search|Publisher|Subject|Any|measures|could|Save|Copy|Add|Remove|Difference|Definitions|Explorer)\b/g) ?? []).map((word) => `${name}: ${word}`));
  }
  return [...new Set(left)];
}, []);

await cases.same("S-EXPL-015-2", 'no English name => "Powiat krakowski (PL)"', async () => {
  const files = lake({ births: { areas: [POLAND, area("TERC:1206", "voivodeship", "Powiat krakowski", "")] } }, [...LINES, line("only", { name_en: "", name_pl: "Tylko po polsku" })]);
  const screen = await (await page.table()).again({ visit: "/explorer/m/births", files });
  const list = await (await page.list()).again({ files, visit: "/explorer?text=tylko" });
  return [(await grid(screen)).rows[1].heads.at(-1), await list.says("Tylko po polsku (PL)")];
}, ["Powiat krakowski (PL)", true]);
await cases.same("S-EXPL-015-3", "English => English", async () => {
  const start = await (await page.table()).again();
  const without = await title(start);
  await press(start, "Polski");
  await soon(() => title(start), "Ludność");
  await start.page.reload();
  const kept = await soon(() => title(start), "Ludność");
  await press(start, "English");
  await start.page.reload();
  return [without, kept, await soon(() => title(start), "Population"), await start.page.getByRole("button", { name: "English", exact: true }).getAttribute("aria-pressed")];
}, ["Population", "Ludność", "Population", "true"]);
await cases.same("S-EXPL-015-4", "3 pages => 3 changed", async () => {
  let changed = 0;
  for (const [name, words] of [["list", "Znajdź wskaźnik"], ["table", "Ludność"], ["compare", "Różnica"]]) {
    const screen = await polish(name);
    changed += (await screen.says(words)) === true && (await screen.page.locator("[lang=pl]").count()) > 0 ? 1 : 0;
  }
  return `${changed} changed`;
}, "3 changed");
await cases.same("S-EXPL-015-1", "everyone can use it: no barrier that a script finds", async () => barriers(await polish("table"), 360), []);
await cases.end();
