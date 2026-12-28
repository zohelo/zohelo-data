/*
Scenario check of EXPL-055: Polish and English.

Written by the architect before the code. The parts:

  src/explorer/compare/page.tsx      takes every text through say() of useWords(WORDS), names from nameOf(), numbers from number(); all other parts do so already.
  src/explorer/language/Switch.tsx   <div role="group" aria-label="Language"> with the buttons "English" and "Polski", the chosen one with aria-pressed="true". The choice is kept in localStorage "explorer-language"; without one
                                     the explorer is English. All pages follow at once, without a new load of values; the address stays.
  src/explorer/Frame.tsx             has the switch, and gives its content lang="pl" or lang="en".
  Polish words that this check looks for: Find a measure: Znajdź wskaźnik; What to show: Co pokazać; Show: Pokaż; Areas: Obszary; Definitions: Definicje; Difference: Różnica;
      The list could not be loaded: Nie udało się wczytać listy.
*/
import { Cases, plain } from "../browser.mjs";
import { grid, loads, soon } from "../explorer.mjs";
import { polish, press, title } from '../worlds/explorer_language.mjs';

const PROVES = ["portal/app/src/explorer/compare/page.tsx", "portal/app/src/explorer/language/Switch.tsx", "portal/app/src/explorer/language/words.ts", "portal/app/src/explorer/Frame.tsx"];

const cases = new Cases();

await cases.same("S-EXPL-055-1", "Ludność => Population, same table", async () => {
  const screen = await polish("table", { special: { values: { "population|PL|2025": [1234.5, ""] } } });
  const [before, old] = [await soon(() => title(screen), "Ludność"), await grid(screen)];
  const words = plain(await screen.page.locator("main").innerText());
  await press(screen, "English");
  const [after, now] = [await soon(() => title(screen), "Population"), await grid(screen)];
  const size = (g) => `${g.rows.length} x ${g.rows[0].cells.length}`;
  return [`${before} => ${after}, ${size(old) === size(now) ? "same table" : "another table"}`, words.includes("Co pokazać"), words.includes("Pokaż"), old.rows[0].heads.at(-1), old.rows[0].cells[9], now.rows[0].cells[9], (await loads(screen)).length];
}, ["Ludność => Population, same table", true, true, "Polska", "1 234,5", "1,234.5", 1]);
await cases.same("S-EXPL-055-1", "no English word stays in Polish, also when something fails", async () => {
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

await cases.end();
