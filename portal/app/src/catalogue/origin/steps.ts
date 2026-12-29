/** The steps of the origin view: what an entry is made from and used for, one step at a time (CAT-007). */

export type Step = [string, string];

type Kind = "source" | "table" | "kpi" | "file";

const WORDS: [Kind, string, string][] = [
  ["source", "source", "sources"],
  ["table", "table", "tables"],
  ["kpi", "KPI", "KPIs"],
  ["file", "file", "files"],
];

/** Asks /api/catalogue for the steps; any status but 200 throws. */
export async function load(): Promise<Step[]> {
  const response = await fetch("/api/catalogue");
  if (!response.ok) {
    throw new Error(`HTTP ${response.status}`);
  }
  const body = (await response.json()) as { steps: Step[] };
  return body.steps;
}

/** The names one step before and after a name, each once, in alphabetical order. */
export function neighbours(name: string, steps: Step[]): { before: string[]; after: string[] } {
  const before = steps.filter(([, to]) => to === name).map(([from]) => from);
  const after = steps.filter(([from]) => from === name).map(([, to]) => to);
  return { before: unique(before), after: unique(after) };
}

/** Names in words, such as "1 table" or "2 tables, 7 KPIs", in the order sources, tables, KPIs, files. */
export function count(names: string[]): string {
  const parts: string[] = [];
  for (const [kind, one, many] of WORDS) {
    const total = names.filter((name) => kindOf(name) === kind).length;
    if (total > 0) {
      parts.push(`${total} ${total === 1 ? one : many}`);
    }
  }
  return parts.length > 0 ? parts.join(", ") : "nothing";
}

function kindOf(name: string): Kind {
  if (name.startsWith("source:")) {
    return "source";
  }
  if (name.startsWith("kpi:")) {
    return "kpi";
  }
  if (name.startsWith("file:")) {
    return "file";
  }
  return "table";
}

function unique(names: string[]): string[] {
  return [...new Set(names)].sort();
}
