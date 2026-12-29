/**
 * The language of the explorer: one choice for the whole portal, kept in the browser, and the words of each part.
 */
import { useSyncExternalStore } from "react";

export type Language = "en" | "pl";

const KEY = "explorer-language";
const listeners = new Set<() => void>();

function read(): Language {
  return localStorage.getItem(KEY) === "pl" ? "pl" : "en";
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

function choose(language: Language): void {
  localStorage.setItem(KEY, language);
  listeners.forEach((listener) => listener());
}

/** The chosen language and the function that changes it; every user of it follows at once. */
export function useLanguage(): [Language, (language: Language) => void] {
  const language = useSyncExternalStore(subscribe, read);
  return [language, choose];
}

function formatNumber(value: number, digits?: number): string {
  const places =
    digits === undefined
      ? { minimumFractionDigits: 0, maximumFractionDigits: 3 }
      : { minimumFractionDigits: digits, maximumFractionDigits: digits };
  return value.toLocaleString("en-US", places);
}

/** The words of one part of the explorer, in the chosen language. */
export function useWords<T extends Record<string, string>>(
  own: T,
): {
  language: Language;
  say: (text: keyof T & string, values?: Record<string, string>) => string;
  nameOf: (thing: { name_en: string; name_pl: string }) => string;
  number: (value: number, digits?: number) => string;
} {
  const [language] = useLanguage();

  const say = (text: keyof T & string, values: Record<string, string> = {}): string => {
    const words: string = language === "pl" ? own[text] : text;
    return Object.entries(values).reduce(
      (done: string, [key, value]: [string, string]) => done.replace(`{${key}}`, value),
      words,
    );
  };

  const nameOf = (thing: { name_en: string; name_pl: string }): string => {
    if (language === "en") {
      return thing.name_en !== "" ? thing.name_en : `${thing.name_pl} (PL)`;
    }
    return thing.name_pl !== "" ? thing.name_pl : `${thing.name_en} (EN)`;
  };

  const number = (value: number, digits?: number): string => {
    const english = formatNumber(value, digits);
    if (language === "en") {
      return english;
    }
    return english.replace(/,/g, "\u202f").replace(".", ",");
  };

  return { language, say, nameOf, number };
}
