/*
Scenario check of EXPL-056: Polish and English.

Written by the architect before the code. The parts:

  src/explorer/compare/page.tsx      takes every text through say() of useWords(WORDS), names from nameOf(), numbers from number(); all other parts do so already.
  src/explorer/language/Switch.tsx   <div role="group" aria-label="Language"> with the buttons "English" and "Polski", the chosen one with aria-pressed="true". The choice is kept in localStorage "explorer-language"; without one
                                     the explorer is English. All pages follow at once, without a new load of values; the address stays.
  src/explorer/Frame.tsx             has the switch, and gives its content lang="pl" or lang="en".
  Polish words that this check looks for: Find a measure: Znajdź wskaźnik; What to show: Co pokazać; Show: Pokaż; Areas: Obszary; Definitions: Definicje; Difference: Różnica;
      The list could not be loaded: Nie udało się wczytać listy.
*/
import { barriers, Cases } from "../browser.mjs";
import { area, grid, lake, line, LINES, POLAND, soon } from "../explorer.mjs";
import { page, polish, press, title } from '../worlds/explorer_language.mjs';

const PROVES = ["portal/app/src/explorer/compare/page.tsx", "portal/app/src/explorer/language/Switch.tsx", "portal/app/src/explorer/language/words.ts", "portal/app/src/explorer/Frame.tsx"];

const cases = new Cases();

await cases.same("S-EXPL-056-2", 'no English name => "Powiat krakowski (PL)"', async () => {
  const files = lake({ births: { areas: [POLAND, area("TERC:1206", "voivodeship", "Powiat krakowski", "")] } }, [...LINES, line("only", { name_en: "", name_pl: "Tylko po polsku" })]);
  const screen = await (await page.table()).again({ visit: "/explorer/m/births", files });
  const list = await (await page.list()).again({ files, visit: "/explorer?text=tylko" });
  return [(await grid(screen)).rows[1].heads.at(-1), await list.says("Tylko po polsku (PL)")];
}, ["Powiat krakowski (PL)", true]);
await cases.same("S-EXPL-056-3", "English => English", async () => {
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
await cases.same("S-EXPL-056-1", "3 pages => 3 changed", async () => {
  let changed = 0;
  for (const [name, words] of [["list", "Znajdź wskaźnik"], ["table", "Ludność"], ["compare", "Różnica"]]) {
    const screen = await polish(name);
    changed += (await screen.says(words)) === true && (await screen.page.locator("[lang=pl]").count()) > 0 ? 1 : 0;
  }
  return `${changed} changed`;
}, "3 changed");
await cases.same("S-EXPL-056-1", "everyone can use it: no barrier that a script finds", async () => barriers(await polish("table"), 360), []);
await cases.end();
