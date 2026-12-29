/*
Scenario check of EXPL-015: the choice of the language.

Written by the architect before the code. The parts:

  src/explorer/language/words.ts     export type Language = "en" | "pl";
      export function useWords<T extends Record<string, string>>(own: T): { language: Language; say(text: keyof T & string, values?: Record<string, string>): string;
          nameOf(thing: { name_en: string; name_pl: string }): string; number(value: number, digits?: number): string }
          Every part of the explorer has its own list, English text to Polish text:  const WORDS = { "Show {n} rows": "Pokaż {n} wierszy" } as const;
          say("Show {n} rows", { n: "5" }) gives the text in the chosen language with {n} filled in.
      nameOf      in English name_en, or name_pl + " (PL)" when it is empty; in Polish name_pl, or name_en + " (EN)"
      number      "1,234.5" in English, "1 234,5" in Polish (a decimal comma, a narrow space between groups of three from 1,000 on); digits fixes the places
      export function useLanguage(): [Language, (language: Language) => void]     one choice for the whole portal; everything that uses it follows at once
          Kept in localStorage "explorer-language"; without one the language is English.
  src/explorer/language/Switch.tsx   export default Switch: <div role="group" aria-label="Language"> with the buttons "English" and "Polski", the chosen one with
                                     aria-pressed="true". It uses useLanguage.
*/
import { Cases, mount, once, plain } from "../browser.mjs";

const PROVES = ["portal/app/src/explorer/language/words.ts", "portal/app/src/explorer/language/Switch.tsx"];

const cases = new Cases();
const screen = once(() =>
  mount({
    entry: `
import { createRoot } from "react-dom/client";
import Switch from "@/explorer/language/Switch";
import { useWords } from "@/explorer/language/words";
const WORDS = { "Show {n} rows": "Pokaż {n} wierszy" } as const;
const Part = () => {
  const { language, say, nameOf, number } = useWords(WORDS);
  const names = [{ name_en: "Births", name_pl: "Urodzenia" }, { name_en: "", name_pl: "Powiat krakowski" }, { name_en: "Only English", name_pl: "" }];
  return <p>{[language, say("Show {n} rows", { n: "5" }), ...names.map(nameOf), number(1234.5), number(0.5, 2)].join(" | ")}</p>;
};
createRoot(document.getElementById("root")!).render(<><Switch /><Part /></>);`,
  }),
);
const ENGLISH = "en | Show 5 rows | Births | Powiat krakowski (PL) | Only English | 1,234.5 | 0.50";
const POLISH = "pl | Pokaż 5 wierszy | Urodzenia | Powiat krakowski | Only English (EN) | 1 234,5 | 0,50";
const read = async (page) => plain(await page.locator("p").innerText());
const press = (page, name) => page.getByRole("group", { name: "Language" }).getByRole("button", { name, exact: true }).click();
const pressed = async (page) => {
  await page.locator("p").waitFor();
  return page.locator('button[aria-pressed="true"]').allInnerTexts();
};
await cases.same("S-EXPL-015-1", "Polski, then English", async () => {
  const { page } = await (await screen()).again();
  const first = await read(page);
  await press(page, "Polski");
  const second = await read(page);
  await press(page, "English");
  return [first, second, await read(page)];
}, [ENGLISH, POLISH, ENGLISH]);
await cases.same("S-EXPL-015-3", "Polski => Polski after a new visit", async () => {
  const { page } = await (await screen()).again();
  const before = await pressed(page);
  await press(page, "Polski");
  await page.reload();
  return [before, await pressed(page), await read(page), await page.evaluate(() => localStorage.getItem("explorer-language"))];
}, [["English"], ["Polski"], POLISH, "pl"]);
await cases.end();
