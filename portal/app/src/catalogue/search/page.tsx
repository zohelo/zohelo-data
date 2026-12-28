/**
 * The search on /search (CAT-006): finds sources, tables, columns, dimensions and KPIs by words and filters.
 */
import { type PageInfo, pages } from "../../shell/pages";
import { type Entry, find, KINDS } from "@/catalogue/search/find";
import { type ChangeEvent, useEffect, useMemo, useState } from "react";
import { Link, matchPath, useNavigate, useSearchParams } from "react-router";

const FIRST_SHOWN = 50;

const LAYERS: [string, string][] = [
  ["", "All layers"],
  ["gold", "Gold"],
  ["gold_stage", "Gold stage"],
  ["silver", "Silver"],
  ["bronze", "Bronze"],
  ["meta", "Meta"],
];

const KIND_LABELS: Record<string, string> = {
  kpi: "KPIs",
  measure: "Measures",
  table: "Tables",
  column: "Columns",
  dimension: "Dimensions",
  source: "Sources",
};

const WORD_OF: Record<string, string> = {
  kpi: "KPI",
  measure: "Measure",
  table: "Table",
  column: "Column",
  dimension: "Dimension",
  source: "Source",
};

const HOLD_STATES = ["on hold", "waiting", "ended"];

export const page: PageInfo = { address: "/search", name: "Search" };

interface Filters {
  q: string;
  kind: string;
  layer: string;
}

type Load = { status: "loading" } | { status: "ok"; entries: Entry[] } | { status: "failed"; error: string };

interface ControlsProps {
  text: string;
  layer: string;
  onType: (value: string) => void;
  onLayer: (value: string) => void;
}

interface KindProps {
  counts: Record<string, number>;
  total: number;
  chosen: string;
  onPick: (kind: string) => void;
}

interface LoadedProps {
  found: Entry[];
  inLayer: Entry[];
  chosen: string;
  shown: number;
  onPick: (kind: string) => void;
  onMore: () => void;
}

/** The filters that the address holds. */
function filtersOf(params: URLSearchParams): Filters {
  return { q: params.get("q") ?? "", kind: params.get("kind") ?? "", layer: params.get("layer") ?? "" };
}

/** The address of the filters; an empty part is left out. */
function addressFor(filters: Filters): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(filters)) {
    if (value !== "") {
      params.set(key, value);
    }
  }
  const query = params.toString();
  return query === "" ? "/search" : `/search?${query}`;
}

/** The number of results as the page writes it. */
function countWords(count: number): string {
  if (count === 0) {
    return "0 results. Try a shorter word or fewer filters.";
  }
  return `${count.toLocaleString("en-US")} ${count === 1 ? "result" : "results"}`;
}

/** The number of entries of each kind. */
function countKinds(entries: Entry[]): Record<string, number> {
  const counts: Record<string, number> = {};
  for (const entry of entries) {
    counts[entry.kind] = (counts[entry.kind] ?? 0) + 1;
  }
  return counts;
}

/** The entries of the answer; a refusal is an error with its status. */
async function readList(response: Response): Promise<Entry[]> {
  if (!response.ok) {
    throw new Error(`HTTP ${response.status}`);
  }
  const body: { entries: Entry[] } = await response.json();
  return body.entries;
}

/** The list of the catalogue, asked again whenever attempt changes. */
function useList(attempt: number): Load {
  const [load, setLoad] = useState<Load>({ status: "loading" });
  useEffect((): (() => void) => {
    let live = true;
    setLoad({ status: "loading" });
    fetch("/api/catalogue")
      .then(readList)
      .then((entries: Entry[]): void => {
        if (live) {
          setLoad({ status: "ok", entries });
        }
      })
      .catch((fault: Error): void => {
        if (live) {
          setLoad({ status: "failed", error: fault.message });
        }
      });
    return (): void => {
      live = false;
    };
  }, [attempt]);
  return load;
}

/** The address of an entry's page, as text when no page of the portal has that address. */
function hrefOf(entry: Entry): string {
  if (entry.kind === "kpi" || entry.kind === "measure") {
    return `/explorer/m/${encodeURIComponent(entry.name)}`;
  }
  if (entry.kind === "table") {
    return `/table/${encodeURIComponent(entry.name)}`;
  }
  if (entry.kind === "column") {
    return `/table/${encodeURIComponent(entry.table ?? "")}`;
  }
  if (entry.kind === "source") {
    return `/source/${encodeURIComponent(entry.name)}`;
  }
  return "";
}

/** The address of an entry's page, when a page of the portal has that address. */
function linkOf(entry: Entry): string | undefined {
  const href = hrefOf(entry);
  if (href === "") {
    return undefined;
  }
  const known = pages.some((p: PageInfo): boolean => matchPath(p.address, href) !== null);
  return known ? href : undefined;
}

/** The title of an entry. */
function titleOf(entry: Entry): string {
  if (entry.kind === "table") {
    return entry.name;
  }
  if (entry.kind === "column") {
    return entry.name.split(".").pop() ?? entry.name;
  }
  return entry.name_pl || entry.name_en || entry.name;
}

/** The line under the title of an entry. */
function lineOf(entry: Entry): string {
  if (entry.kind === "kpi" || entry.kind === "measure") {
    return [entry.name_en, entry.unit].filter((part): part is string => Boolean(part)).join(", ");
  }
  if (entry.kind === "table") {
    return entry.row ? `One row is ${entry.row}` : (entry.description ?? "");
  }
  if (entry.kind === "column") {
    return `In ${entry.table ?? ""}`;
  }
  if (entry.kind === "dimension") {
    return entry.name;
  }
  return entry.publisher ?? "";
}

/** The mark of a state; "on hold", "waiting" and "ended" are a hold. */
function StateMark({ state }: { state: string }) {
  const label = state.charAt(0).toUpperCase() + state.slice(1);
  return <mark className={HOLD_STATES.includes(state) ? "hold" : "state"}>{label}</mark>;
}

/** One result: its kind, its title (a link when a page has it), its line and its state. */
function ResultItem({ entry }: { entry: Entry }) {
  const href = linkOf(entry);
  const title = titleOf(entry);
  return (
    <li>
      <span>{WORD_OF[entry.kind]}</span> {href ? <Link to={href}>{title}</Link> : title} {lineOf(entry)}{" "}
      {entry.state && <StateMark state={entry.state} />}
    </li>
  );
}

/** The list of results with a title for each. */
function Results({ entries }: { entries: Entry[] }) {
  return (
    <ul aria-label="Results">
      {entries.map((entry: Entry) => (
        <ResultItem key={`${entry.kind}/${entry.name}`} entry={entry} />
      ))}
    </ul>
  );
}

/** The field, its Clear button and the layer to choose. */
function Controls({ text, layer, onType, onLayer }: ControlsProps) {
  return (
    <div>
      <input
        type="search"
        aria-label="Find a measure, table or source"
        value={text}
        onChange={(event: ChangeEvent<HTMLInputElement>): void => onType(event.target.value)}
      />
      {text !== "" && (
        <button type="button" onClick={(): void => onType("")}>
          Clear
        </button>
      )}
      <label htmlFor="layer">Layer</label>
      <select
        id="layer"
        value={layer}
        onChange={(event: ChangeEvent<HTMLSelectElement>): void => onLayer(event.target.value)}
      >
        {LAYERS.map(([value, label]: [string, string]) => (
          <option key={value} value={value}>
            {label}
          </option>
        ))}
      </select>
    </div>
  );
}

/** The buttons of the kinds with their numbers; the chosen one is pressed. */
function KindButtons({ counts, total, chosen, onPick }: KindProps) {
  const shown = KINDS.filter((kind: string): boolean => (counts[kind] ?? 0) > 0 || kind === chosen);
  return (
    <div role="group" aria-label="Kind">
      <button type="button" aria-pressed={chosen === ""} onClick={(): void => onPick("")}>
        All {total}
      </button>
      {shown.map((kind: string) => (
        <button key={kind} type="button" aria-pressed={chosen === kind} onClick={(): void => onPick(kind)}>
          {KIND_LABELS[kind]} {counts[kind] ?? 0}
        </button>
      ))}
    </div>
  );
}

/** The message that the list could not be loaded, with the status and a way to try again. */
function Waiting({ error, again }: { error: string; again: () => void }) {
  return (
    <div role="alert">
      <p>The list could not be loaded.</p>
      <p>{error}</p>
      <button type="button" onClick={again}>
        Try again
      </button>
    </div>
  );
}

/** The number, the kinds and the results of a loaded list. */
function Loaded({ found, inLayer, chosen, shown, onPick, onMore }: LoadedProps) {
  return (
    <>
      <p role="status">{countWords(found.length)}</p>
      <KindButtons counts={countKinds(inLayer)} total={inLayer.length} chosen={chosen} onPick={onPick} />
      <Results entries={found.slice(0, shown)} />
      {found.length > shown && (
        <button type="button" onClick={onMore}>
          Show more
        </button>
      )}
    </>
  );
}

/** The search page: a field, a layer, kinds and the results, all kept in the address. */
export default function Search() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const [attempt, setAttempt] = useState(0);
  const [shown, setShown] = useState(FIRST_SHOWN);
  const load = useList(attempt);
  const filters = filtersOf(params);
  const [text, setText] = useState(filters.q);
  const inLayer = useMemo(
    (): Entry[] => (load.status === "ok" ? find(load.entries, text, { layer: filters.layer || undefined }) : []),
    [load, text, filters.layer],
  );
  const found = inLayer.filter((entry: Entry): boolean => filters.kind === "" || entry.kind === filters.kind);

  function move(next: Filters): void {
    setShown(FIRST_SHOWN);
    navigate(addressFor(next), { replace: true });
  }

  function typeText(value: string): void {
    setText(value);
    move({ q: value, kind: filters.kind, layer: filters.layer });
  }

  return (
    <main>
      <h1>Search</h1>
      <Controls
        text={text}
        layer={filters.layer}
        onType={typeText}
        onLayer={(layer: string): void => move({ q: text, kind: filters.kind, layer })}
      />
      {load.status === "failed" && <Waiting error={load.error} again={(): void => setAttempt(attempt + 1)} />}
      {load.status === "ok" && (
        <Loaded
          found={found}
          inLayer={inLayer}
          chosen={filters.kind}
          shown={shown}
          onPick={(kind: string): void => move({ q: text, kind, layer: filters.layer })}
          onMore={(): void => setShown(shown + FIRST_SHOWN)}
        />
      )}
    </main>
  );
}
