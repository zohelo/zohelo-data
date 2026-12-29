/** The columns of a table: name, type, what it means and the share of empty values (PORT-052). */

export interface Column {
  kind: string;
  name: string;
  table: string;
  type?: string;
  description?: string;
  empty?: number;
}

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

/** The columns of a table in their order, as a table with a caption. */
export default function Columns({ columns }: { columns: Column[] }) {
  return (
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
          {columns.map((column, index) => (
            <tr key={`${index}-${column.name}`}>
              <td>{shortName(column)}</td>
              <td>{column.type ?? ""}</td>
              <td>{column.description ?? ""}</td>
              <td style={{ textAlign: "right" }}>{share(column.empty)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
