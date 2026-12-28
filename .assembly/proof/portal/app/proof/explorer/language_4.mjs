/*
Scenario check of EXPL-047: what is known about a measure speaks Polish and English.

Written by the architect before the code. The parts:

  src/explorer/measure/About.tsx   takes every text through say() of useWords(WORDS) (src/explorer/language/words.ts, already there). Its list stands in the
                      file:  const WORDS = { "Show": "Pokaż" } as const;  Names of measures, areas, breakdowns and their members come from nameOf(),
                      numbers from number(). Texts that a helper file gives are looked up in the list too. Nothing else changes.
  Polish words that later checks look for: Find a measure: Znajdź wskaźnik; What to show: Co pokazać; Show: Pokaż; Areas: Obszary; Definitions: Definicje;
      Difference: Różnica; The list could not be loaded: Nie udało się wczytać listy.
*/
import { Cases } from "../browser.mjs";
import { unspoken } from "../spoken.mjs";

const PROVES = ["portal/app/src/explorer/measure/About.tsx"];

const cases = new Cases();
await cases.same("S-EXPL-047-1", "every text of measure/About.tsx has Polish words", () => unspoken("src/explorer/measure/About.tsx"), []);
await cases.end();
