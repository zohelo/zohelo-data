/** The origin view: what an entry is made from and used for, one step at a time (CAT-007). */
import { type KeyboardEvent, useEffect, useRef, useState } from "react";
import { count, load, neighbours, type Step } from "./steps";

type Loading = { status: "waiting" } | { status: "ready"; steps: Step[] } | { status: "failed"; detail: string };

const flowStyle = { display: "flex", flexWrap: "wrap", gap: "1rem" } as const;
const columnStyle = { display: "flex", flexDirection: "column", gap: "0.5rem", minWidth: "12rem" } as const;

/** The name without its prefix source:, kpi: or file:. */
function shown(name: string): string {
  return name.replace(/^(source|kpi|file):/, "");
}

const itemsIn = (column: Element): HTMLElement[] => [...column.querySelectorAll<HTMLElement>("[data-item]")];

/** Arrow keys: up and down inside a column, left and right to the first name of the next column. */
function moveFocus(event: KeyboardEvent<HTMLDivElement>): void {
  const columns = [...event.currentTarget.querySelectorAll<HTMLElement>("[data-column]")];
  const here = event.target as HTMLElement;
  const column = columns.findIndex((col) => col.contains(here));
  const rows = columns.map(itemsIn);
  const own = rows[column] ?? [];
  const at = own.indexOf(here);
  switch (event.key) {
    case "ArrowDown":
      own[Math.min(at + 1, own.length - 1)]?.focus();
      break;
    case "ArrowUp":
      own[Math.max(at - 1, 0)]?.focus();
      break;
    case "ArrowLeft":
      rows[column - 1]?.[0]?.focus();
      break;
    case "ArrowRight":
      rows[column + 1]?.[0]?.focus();
      break;
    default:
      return;
  }
  event.preventDefault();
}

/** The three columns for a loaded list; the name in the middle is kept until the name changes. */
function Loaded({
  name,
  steps,
  onOpen,
}: {
  name: string;
  steps: Step[];
  onOpen?: (name: string) => void;
}) {
  const [current, setCurrent] = useState(name);
  const middle = useRef<HTMLParagraphElement>(null);
  const { before, after } = neighbours(current, steps);

  function choose(next: string): void {
    setCurrent(next);
    onOpen?.(next);
    middle.current?.focus();
  }

  return (
    <div onKeyDown={moveFocus} style={flowStyle}>
      <div data-column style={columnStyle}>
        <h2>{`${count(before)} before`}</h2>
        <ul aria-label="Made from">
          {before.map((item) => (
            <li key={item}>
              <button type="button" tabIndex={-1} data-item onClick={() => choose(item)}>
                {shown(item)}
              </button>
            </li>
          ))}
        </ul>
      </div>
      <div data-column style={columnStyle}>
        <p ref={middle} tabIndex={0} aria-current="true" data-item>
          {shown(current)}
        </p>
      </div>
      <div data-column style={columnStyle}>
        <h2>{`${count(after)} after`}</h2>
        <ul aria-label="Used for">
          {after.map((item) => (
            <li key={item}>
              <button type="button" tabIndex={-1} data-item onClick={() => choose(item)}>
                {shown(item)}
              </button>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}

/** What an entry is made from and used for, one step at a time (CAT-007). */
export default function Origin({ name, onOpen }: { name: string; onOpen?: (name: string) => void }) {
  const [loading, setLoading] = useState<Loading>({ status: "waiting" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let live = true;
    load().then(
      (steps) => {
        if (live) {
          setLoading({ status: "ready", steps });
        }
      },
      (fault: Error) => {
        if (live) {
          setLoading({ status: "failed", detail: fault.message });
        }
      },
    );
    return () => {
      live = false;
    };
  }, [attempt]);

  function retry(): void {
    setLoading({ status: "waiting" });
    setAttempt((tries) => tries + 1);
  }

  return (
    <section aria-label="Made from and used for">
      {loading.status === "waiting" && <p role="status">Waiting for the list.</p>}
      {loading.status === "failed" && (
        <div role="alert">
          <p>Made from and used for could not be read.</p>
          <p>{loading.detail}</p>
          <button type="button" onClick={retry}>
            Try again
          </button>
        </div>
      )}
      {loading.status === "ready" && (
        <Loaded key={name} name={name} steps={loading.steps} onOpen={onOpen} />
      )}
    </section>
  );
}
