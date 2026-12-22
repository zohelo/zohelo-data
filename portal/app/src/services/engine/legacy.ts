/** Bridge between the engine catalog and the `DatabaseInfo[]` shape of the data explorer. */

import type { DatabaseInfo, TableInfo } from "@/store/types";
import type { CatalogSnapshot } from "./types";

/** Renders a catalog snapshot in the shape the data explorer consumes. */
export const catalogToDatabaseInfo = (snapshot: CatalogSnapshot): DatabaseInfo[] =>
  snapshot.databases.map((database) => ({
    name: database.name,
    tables: database.tables.map((table): TableInfo => ({
      name: table.name,
      schema: table.schema,
      relationType: table.relationType,
      columns: table.columns,
      rowCount: table.rowCount,
      createdAt: snapshot.capturedAt,
    })),
  }));
