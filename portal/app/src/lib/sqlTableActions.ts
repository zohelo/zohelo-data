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

const PREVIEW_ROW_LIMIT = 100;

export function selectAllFromRelation(relation: string, total?: number | null): string {
  let header = `-- First ${PREVIEW_ROW_LIMIT} rows, total not known`;
  if (typeof total === "number" && Number.isFinite(total) && total >= 0) {
    const formatted = total.toLocaleString("en-US");
    header =
      total <= PREVIEW_ROW_LIMIT
        ? `-- All ${formatted} rows`
        : `-- First ${PREVIEW_ROW_LIMIT} of ${formatted} rows`;
  }
  return `${header}\nSELECT * FROM ${relation} LIMIT ${PREVIEW_ROW_LIMIT};`;
}
