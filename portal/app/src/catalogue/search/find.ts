/**
 * The search of the catalogue: finds entries by the words in their names and descriptions, without capitals or marks.
 */

export interface Entry {
  kind: string;
  name: string;
  name_en?: string;
  name_pl?: string;
  description?: string;
  row?: string;
  unit?: string;
  publisher?: string;
  table?: string;
}

export interface Filter {
  kind?: string;
  layer?: string;
}

export const KINDS: string[] = ["kpi", "measure", "table", "column", "dimension", "source"];

/** The text in small letters, without marks; ł becomes l. */
export function plainText(text: string): string {
  return text.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/ł/g, "l");
}

/** The names of an entry in the search form: its name, its English and its Polish name. */
function namesOf(entry: Entry): string {
  return plainText([entry.name, entry.name_en ?? "", entry.name_pl ?? ""].join(" "));
}

/** The names and the description of an entry in the search form. */
function textOf(entry: Entry): string {
  return plainText([entry.name, entry.name_en ?? "", entry.name_pl ?? "", entry.description ?? ""].join(" "));
}

/** True when a table or column stands in the layer, the part of its name before the first point. */
function inLayer(entry: Entry, layer: string): boolean {
  return (entry.kind === "table" || entry.kind === "column") && entry.name.split(".")[0] === layer;
}

/** True when the entry is of a kind in KINDS, of the chosen filter, and has every word in its text. */
function matches(entry: Entry, words: string[], filter: Filter): boolean {
  if (!KINDS.includes(entry.kind)) {
    return false;
  }
  if (filter.kind !== undefined && entry.kind !== filter.kind) {
    return false;
  }
  if (filter.layer !== undefined && !inLayer(entry, filter.layer)) {
    return false;
  }
  const haystack = textOf(entry);
  return words.every((word: string): boolean => haystack.includes(word));
}

/** The entries that have every word of the text, in the order of the kinds; names with the words come first. */
export function find(entries: Entry[], text: string, filter: Filter = {}): Entry[] {
  const words = plainText(text)
    .split(/\s+/)
    .filter((word: string): boolean => word !== "");
  const rank = (entry: Entry): number => {
    const names = namesOf(entry);
    const inName = words.every((word: string): boolean => names.includes(word));
    return KINDS.indexOf(entry.kind) * 2 + (inName ? 0 : 1);
  };
  const kept = entries.filter((entry: Entry): boolean => matches(entry, words, filter));
  return kept.sort((a: Entry, b: Entry): number => rank(a) - rank(b));
}
