/*
Scenario check of EXPL-054: the progress of loading speaks Polish and English.

Written by the architect before the code. The parts:

  src/explorer/values/Progress.tsx   takes every text through say() of useWords(WORDS) (src/explorer/language/words.ts, already there). Its list stands in the
                      file:  const WORDS = { "Show": "Pokaż" } as const;  Names of measures, areas, breakdowns and their members come from nameOf(),
                      numbers from number(). Texts that a helper file gives are looked up in the list too. Nothing else changes.
  Polish words that later checks look for: Find a measure: Znajdź wskaźnik; What to show: Co pokazać; Show: Pokaż; Areas: Obszary; Definitions: Definicje;
      Difference: Różnica; The list could not be loaded: Nie udało się wczytać listy.
*/
import { Cases } from "../browser.mjs";
import { unspoken } from "../spoken.mjs";

const PROVES = ["portal/app/src/explorer/values/Progress.tsx"];

const cases = new Cases();
await cases.same("S-EXPL-054-1", "every text of values/Progress.tsx has Polish words", () => unspoken("src/explorer/values/Progress.tsx"), []);
await cases.end();
