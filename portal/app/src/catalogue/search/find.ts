/**
 * The search of the catalogue in memory: words, kind and layer, in the order that /search shows.
 */

export interface Entry {
  kind: string;
  name: string;
  name_en?: string;
  name_pl?: string;
  description?: string;
  unit?: string;
  state?: string;
  table?: string;
  publisher?: string;
  row?: string;
}

export interface Choice {
  kind?: string;
  layer?: string;
}

export const KINDS: readonly string[] = ["kpi", "measure", "table", "column", "dimension", "source"];

/** Lower case and without marks: "Zadłużenie" becomes "zadluzenie". */
function normal(text: string): string {
  return text.toLowerCase().replace(/ł/g, "l").normalize("NFD").replace(/[\u0300-\u036f]/g, "");
}

/** The names of an entry, normalized and joined with spaces. */
function namesOf(entry: Entry): string {
  return [entry.name, entry.name_en, entry.name_pl]
    .filter((part): part is string => typeof part === "string")
    .map(normal)
    .join(" ");
}

/** The layer of a table or column: what stands before the first point of its name. */
function layerOf(entry: Entry): string {
  if (entry.kind !== "table" && entry.kind !== "column") {
    return "";
  }
  return normal(entry.name.split(".")[0] ?? "");
}

/** Whether an entry has every word and is of the chosen kind and layer. */
function fits(entry: Entry, words: string[], choice: Choice): boolean {
  if (choice.kind && entry.kind !== choice.kind) {
    return false;
  }
  if (choice.layer && layerOf(entry) !== normal(choice.layer)) {
    return false;
  }
  const haystack = `${namesOf(entry)} ${normal(entry.description ?? "")}`;
  return words.every((word: string): boolean => haystack.includes(word));
}

/** The place of an entry in the order: its kind, then first those with every word in their names. */
function rank(entry: Entry, words: string[]): number {
  const names = namesOf(entry);
  const inNames = words.every((word: string): boolean => names.includes(word)) ? 0 : 1;
  const at = KINDS.indexOf(entry.kind);
  return (at < 0 ? KINDS.length : at) * 2 + inNames;
}

/** The entries that the text, kind and layer find, in the order of the search. */
export function find(entries: Entry[], text: string, choice: Choice = {}): Entry[] {
  const words = normal(text)
    .split(" ")
    .filter((word: string): boolean => word !== "");
  return entries
    .filter((entry: Entry): boolean => fits(entry, words, choice))
    .map((entry: Entry) => ({ entry, rank: rank(entry, words) }))
    .sort((a, b) => a.rank - b.rank)
    .map((item) => item.entry);
}
