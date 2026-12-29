/**
 * The search page of the catalogue (CAT-006, CAT-013, CAT-014, CAT-015): one field for KPIs, measures, tables, columns,
 * dimensions and sources, the layer, the number of results, the buttons of the kinds, and the first 50 results with
 * "Show more". What is typed and chosen stays in the address. When the list cannot be loaded, the page says so and
 * offers to try again.
 */
import { type ChangeEvent, useEffect, useMemo, useState } from "react";
import { Link, matchPath, useSearchParams } from "react-router";
import { pages, type Page } from "@/shell/pages";
import { type Entry, type Filter, find, KINDS } from "./find";

export const page = { address: "/search", name: "Search" };

const PAGE = 50;
const HOLD_STATES: string[] = ["on hold", "waiting", "ended"];

const LAYERS: [string, string][] = [
  ["", "All layers"],
  ["gold", "Gold"],
  ["gold_stage", "Gold stage"],
  ["silver", "Silver"],
  ["bronze", "Bronze"],
  ["meta", "Meta"],
];

interface Listed extends Entry {
  state?: string;
}

interface CatalogueFile {
  entries: Listed[];
}

interface Address {
  q: string;
  kind: string;
  layer: string;
}

const KIND_WORD: Record<string, string> = {
  kpi: "KPI",
  measure: "Measure",
  table: "Table",
  column: "Column",
  dimension: "Dimension",
  source: "Source",
};

const KIND_PLURAL: Record<string, string> = {
  kpi: "KPIs",
  measure: "Measures",
  table: "Tables",
  column: "Columns",
  dimension: "Dimensions",
  source: "Sources",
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

/** The address the title of an entry leads to; "" when no page shows it. */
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
  if (entry.kind === "dimension") {
    return "";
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
  const unit = entry.unit ?? "";
  return unit === "" ? (entry.name_en ?? "") : `${entry.name_en ?? ""}, ${unit}`;
}

/** The address with its empty parts left out. */
function addressOf(next: Address): Record<string, string> {
  return Object.fromEntries(Object.entries(next).filter(([, value]: [string, string]): boolean => value !== ""));
}

/** The state of an entry with its first letter large; the states on hold are marked. */
function StateMark({ state }: { state: string }) {
  const label = state.charAt(0).toUpperCase() + state.slice(1);
  return <span data-hold={HOLD_STATES.includes(state) ? "true" : undefined}>{label}</span>;
}

/** One result: its kind, its title (a link when a page shows it), a line about it and its state. */
function Result({ entry }: { entry: Listed }) {
  const path = pathOf(entry);
  const linked = path !== "" && pages.some((known: Page): boolean => matchPath(known.address, path) !== null);
  const title = titleOf(entry);
  return (
    <li>
      <span>{KIND_WORD[entry.kind]}</span>{" "}
      {linked ? <Link to={path}>{title}</Link> : <span>{title}</span>}{" "}
      <span>{lineOf(entry)}</span>{" "}
      {entry.state ? <StateMark state={entry.state} /> : null}
    </li>
  );
}

/** The alert for a list that could not be loaded, with the reason and a button to try again. */
function Failed({ detail, onRetry }: { detail: string; onRetry: () => void }) {
  return (
    <div role="alert">
      <p>{`The list could not be loaded. ${detail}`}</p>
      <button type="button" onClick={onRetry}>Try again</button>
    </div>
  );
}

/** The count with its word: "14 results", "1 result"; with none, a hint to change the search. */
function countOf(count: number): string {
  if (count === 0) {
    return "0 results. Try a shorter word or fewer filters.";
  }
  return `${count.toLocaleString("en-US")} ${count === 1 ? "result" : "results"}`;
}

/** The buttons of the kinds with their counts; a kind without results is left out unless it is chosen. */
function Kinds({ found, kind, onChoose }: { found: Listed[]; kind: string; onChoose: (kind: string) => void }) {
  const countOfKind = (name: string): number => found.filter((entry: Listed): boolean => entry.kind === name).length;
  const shown = KINDS.filter((name: string): boolean => countOfKind(name) > 0 || name === kind);
  return (
    <div role="group" aria-label="Kind">
      <button type="button" aria-pressed={kind === ""} onClick={(): void => onChoose("")}>
        All {found.length}
      </button>
      {shown.map((name: string) => (
        <button key={name} type="button" aria-pressed={kind === name} onClick={(): void => onChoose(name)}>
          {KIND_PLURAL[name]} {countOfKind(name)}
        </button>
      ))}
    </div>
  );
}

export default function Search() {
  const [params, setParams] = useSearchParams();
  const [text, setText] = useState(params.get("q") ?? "");
  const [kind, setKind] = useState(params.get("kind") ?? "");
  const [layer, setLayer] = useState(params.get("layer") ?? "");
  const [limit, setLimit] = useState(PAGE);
  const [entries, setEntries] = useState<Listed[]>([]);
  const [failed, setFailed] = useState("");
  const [attempt, setAttempt] = useState(0);

  useEffect((): void => {
    setFailed("");
    fetch("/api/catalogue")
      .then((response: Response): Promise<CatalogueFile> => {
        if (!response.ok) {
          throw new Error(`HTTP ${response.status}`);
        }
        return response.json();
      })
      .then((body: CatalogueFile): void => setEntries(body.entries))
      .catch((fault: Error): void => setFailed(fault.message));
  }, [attempt]);

  const change = (next: Address): void => {
    setText(next.q);
    setKind(next.kind);
    setLayer(next.layer);
    setLimit(PAGE);
    setParams(addressOf(next), { replace: true });
  };

  const found = useMemo((): Listed[] => {
    const scope: Filter = layer === "" ? {} : { layer };
    return find(entries, text, scope) as Listed[];
  }, [entries, text, layer]);
  const shown = kind === "" ? found : found.filter((entry: Listed): boolean => entry.kind === kind);
  return (
    <main>
      <input
        type="search"
        aria-label="Find a measure, table or source"
        value={text}
        onChange={(event: ChangeEvent<HTMLInputElement>): void =>
          change({ q: event.target.value, kind, layer })
        }
      />
      {text !== "" ? (
        <button type="button" onClick={(): void => change({ q: "", kind, layer })}>
          Clear
        </button>
      ) : null}
      <select
        aria-label="Layer"
        value={layer}
        onChange={(event: ChangeEvent<HTMLSelectElement>): void => change({ q: text, kind, layer: event.target.value })}
      >
        {LAYERS.map(([value, label]: [string, string]) => (
          <option key={value} value={value}>
            {label}
          </option>
        ))}
      </select>
      {failed !== "" ? (
        <Failed detail={failed} onRetry={(): void => setAttempt(attempt + 1)} />
      ) : (
        <p role="status">{countOf(shown.length)}</p>
      )}
      <Kinds found={found} kind={kind} onChoose={(name: string): void => change({ q: text, kind: name, layer })} />
      <ul aria-label="Results">
        {shown.slice(0, limit).map((entry: Listed) => (
          <Result key={`${entry.kind}:${entry.name}`} entry={entry} />
        ))}
      </ul>
      {shown.length > limit ? (
        <button type="button" onClick={(): void => setLimit(limit + PAGE)}>
          Show more
        </button>
      ) : null}
    </main>
  );
}
