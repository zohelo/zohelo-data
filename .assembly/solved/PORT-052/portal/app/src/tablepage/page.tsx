/** The page of one table: what a row is and its columns (PORT-018), opened at /table/:name. */
import { useEffect, useState } from "react";
import { useParams } from "react-router";
import Columns, { type Column } from "./Columns";

export const page = { address: "/table/:name", name: "Table" };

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
      <Columns columns={columns} />
    </>
  );
}
