export const SQL_RELATION_DRAG_MIME = "application/x-zohelo-sql-relation";
export const SQL_INSERT_EVENT = "zohelo:insert-sql";

export interface SqlInsertEventDetail {
  sql: string;
  tabId: string;
}

function dispatchSqlInsert(detail: SqlInsertEventDetail): void {
  document.dispatchEvent(new CustomEvent<SqlInsertEventDetail>(SQL_INSERT_EVENT, { detail }));
}

export function queueSqlInsert(detail: SqlInsertEventDetail): void {
  // Menus and the mobile explorer restore focus as they close. Insert only
  // after those two render frames so the editor can keep the final focus.
  requestAnimationFrame(() => requestAnimationFrame(() => dispatchSqlInsert(detail)));
}

export function setSqlRelationDragData(dataTransfer: DataTransfer, relation: string): void {
  dataTransfer.effectAllowed = "copy";
  dataTransfer.setData(SQL_RELATION_DRAG_MIME, relation);
  dataTransfer.setData("text/plain", relation);
}

export function selectAllFromRelation(relation: string, total?: number | null): string {
  let prefix = "-- First 100 rows, total not known";
  if (typeof total === "number" && !Number.isNaN(total)) {
    if (total <= 100) {
      prefix = `-- All ${total} rows`;
    } else {
      prefix = `-- First 100 of ${total.toLocaleString("en-US")} rows`;
    }
  }
  return `${prefix}\nSELECT * FROM ${relation} LIMIT 100;`;
}
