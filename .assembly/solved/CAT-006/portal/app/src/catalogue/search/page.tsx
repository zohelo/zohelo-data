/**
 * The search page of the catalogue (CAT-006): one field for KPIs, measures, tables, columns, dimensions and sources.
 */
import { useEffect, useState } from "react";
import { Link, matchPath } from "react-router";
import { pages, type Page } from "@/shell/pages";
import { find, type Entry } from "./find";

export const page = { address: "/search", name: "Search" };

interface CatalogueFile {
  entries: Entry[];
}

const KIND_WORD: Record<string, string> = {
  kpi: "KPI",
  measure: "Measure",
  table: "Table",
  column: "Column",
  dimension: "Dimension",
  source: "Source",
};

/** The title of an entry: its Polish name, else its English name, else its name. */
function titleOf(entry: Entry): string {
  if (entry.kind === "table") {
    return entry.name;
  }
  if (entry.kind === "column") {
    return entry.name.slice(entry.name.lastIndexOf(".") + 1);
  }
  return entry.name_pl ?? entry.name_en ?? entry.name;
}

/** The address the title of an entry leads to. */
function pathOf(entry: Entry): string {
  if (entry.kind === "table") {
    return `/table/${entry.name}`;
  }
  if (entry.kind === "column") {
    return `/table/${entry.table ?? ""}`;
  }
  if (entry.kind === "source") {
    return `/source/${entry.name}`;
  }
  return `/explorer/m/${entry.name}`;
}

/** The line about an entry under its title. */
function lineOf(entry: Entry): string {
  if (entry.kind === "table") {
    return entry.row ? `One row is ${entry.row}` : (entry.description ?? "");
  }
  if (entry.kind === "column") {
    return `In ${entry.table ?? ""}`;
  }
  if (entry.kind === "dimension") {
    return entry.name;
  }
  if (entry.kind === "source") {
    return entry.publisher ?? "";
  }
  return [entry.name_en ?? "", entry.unit ?? ""].filter((part: string): boolean => part !== "").join(" ");
}

/** One result: its kind, its title (a link when a page shows it) and a line about it. */
function Result({ entry }: { entry: Entry }) {
  const path = pathOf(entry);
  const linked = pages.some((known: Page): boolean => matchPath(known.address, path) !== null);
  const title = titleOf(entry);
  return (
    <li>
      <span>{KIND_WORD[entry.kind]}</span>{" "}
      {linked ? <Link to={path}>{title}</Link> : <span>{title}</span>}{" "}
      <span>{lineOf(entry)}</span>
    </li>
  );
}

/** The count with its word: "14 results", "1 result". */
function countOf(count: number): string {
  return `${count.toLocaleString("en-US")} ${count === 1 ? "result" : "results"}`;
}

export default function Search() {
  const [text, setText] = useState("");
  const [entries, setEntries] = useState<Entry[]>([]);

  useEffect((): void => {
    fetch("/api/catalogue")
      .then((response: Response): Promise<CatalogueFile> => {
        if (!response.ok) {
          throw new Error(`HTTP ${response.status}`);
        }
        return response.json();
      })
      .then((body: CatalogueFile): void => setEntries(body.entries));
  }, []);

  const found = find(entries, text);
  return (
    <main>
      <input
        type="search"
        aria-label="Find a measure, table or source"
        value={text}
        onChange={(event: React.ChangeEvent<HTMLInputElement>): void => setText(event.target.value)}
      />
      <p role="status">{countOf(found.length)}</p>
      <ul aria-label="Results">
        {found.map((entry: Entry) => (
          <Result key={`${entry.kind}:${entry.name}`} entry={entry} />
        ))}
      </ul>
    </main>
  );
}
