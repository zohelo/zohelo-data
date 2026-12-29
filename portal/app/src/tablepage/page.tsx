/** The page of one table: what a row is and its columns (PORT-018), opened at /table/:name. */
import { useEffect, useState } from "react";
import { useParams } from "react-router";

export const page = { address: "/table/:name", name: "Table" };

interface Column {
  kind: string;
  name: string;
  table: string;
  type?: string;
  description?: string;
  empty?: number;
}

interface Entry {
  name: string;
  name_en: string;
  row: string;
}

interface Table {
  entry: Entry;
  columns: Column[];
}

type Result =
  | { status: "waiting" }
  | { status: "ready"; data: Table }
  | { status: "missing"; name: string }
  | { status: "failed" };

/** The share of empty values in percent: 0 %, 2.1 %, or under 0.1 % when it is above 0 but shows as 0. */
function share(empty: number | undefined): string {
  if (typeof empty !== "number") {
    return "";
  }
  if (empty === 0) {
    return "0 %";
  }
  const percent = empty * 100;
  if (percent < 0.05) {
    return "under 0.1 %";
  }
  return `${percent.toFixed(1)} %`;
}

/** The name of a column without the name of its table in front. */
function shortName(column: Column): string {
  const prefix = `${column.table}.`;
  return column.name.startsWith(prefix) ? column.name.slice(prefix.length) : column.name;
}

/** The table from the API: a result with its status. */
async function load(name: string): Promise<Result> {
  const response = await fetch(`/api/table?name=${encodeURIComponent(name)}`);
  if (response.status === 404) {
    const body = (await response.json()) as { name: string };
    return { status: "missing", name: body.name };
  }
  if (!response.ok) {
    return { status: "failed" };
  }
  return { status: "ready", data: (await response.json()) as Table };
}

export default function TablePage() {
  const { name = "" } = useParams();
  const [result, setResult] = useState<Result>({ status: "waiting" });

  useEffect(() => {
    let live = true;
    load(name).then(
      (next) => {
        if (live) {
          setResult(next);
        }
      },
      () => {
        if (live) {
          setResult({ status: "failed" });
        }
      },
    );
    return () => {
      live = false;
    };
  }, [name]);

  if (result.status === "waiting") {
    return null;
  }
  if (result.status === "missing") {
    return <p>There is no table {result.name}.</p>;
  }
  if (result.status === "failed") {
    return <p role="alert">The table could not be read.</p>;
  }

  const { entry, columns } = result.data;
  return (
    <>
      <h1>{entry.name_en}</h1>
      <p>{entry.name}</p>
      <p>{`One row is ${entry.row}.`}</p>
      <section aria-label="Columns">
        <table>
          <caption>Columns</caption>
          <thead>
            <tr>
              <th>Column</th>
              <th>Type</th>
              <th>What it means</th>
              <th style={{ textAlign: "right" }}>Empty</th>
            </tr>
          </thead>
          <tbody>
            {columns.map((column) => (
              <tr key={column.name}>
                <td>{shortName(column)}</td>
                <td>{column.type ?? ""}</td>
                <td>{column.description ?? ""}</td>
                <td style={{ textAlign: "right" }}>{share(column.empty)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </>
  );
}
