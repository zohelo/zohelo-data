/** Builds the tree of the layers from the folders of the one list of files (/api/drive/v3/files). */
import {
  createDefaultLakehouseTree,
  listDataFilesInFolder,
  listSubfolders,
  resolveLayerFolderId,
  type LakehouseLayer,
  type LakehouseTable,
} from "@/services/lakehouse";

/** The layers before anything is read. */
export const emptyTree = createDefaultLakehouseTree;

/** The files of a table. */
export async function loadTableFiles(
  table: LakehouseTable,
  token: string
): Promise<LakehouseTable> {
  if (!table.id) throw new Error(`Dataset '${table.name}' has no R2 folder.`);
  const files = await listDataFilesInFolder(table.id, token);
  return {
    ...table,
    loaded: true,
    children: files.map((file) => ({ ...file, tableName: table.name, layer: table.layer })),
  };
}

/** The tables of a layer; the files only of tables that are open. */
export async function loadLayer(layer: LakehouseLayer, token: string): Promise<LakehouseLayer> {
  const id = await resolveLayerFolderId(layer.name, token);
  if (!id) return { ...layer, id: null, loaded: true, children: [] };
  const folders = await listSubfolders(id, token);
  folders.sort((a, b) => a.name.localeCompare(b.name));
  const children = await Promise.all(
    folders.map(async (folder) => {
      const previous = layer.children.find((table) => table.id === folder.id);
      const table: LakehouseTable = {
        type: "table",
        name: folder.name,
        id: folder.id,
        layer: layer.name,
        expanded: previous?.expanded ?? false,
        loaded: false,
        children: [],
      };
      return table.expanded ? loadTableFiles(table, token) : table;
    })
  );
  return { ...layer, id, loaded: true, children };
}

/** The tree after a refresh: open layers are read again, closed ones when they are opened. */
export async function reloadTree(tree: LakehouseLayer[], token: string): Promise<LakehouseLayer[]> {
  const fresh: LakehouseLayer[] = [];
  for (const layer of tree)
    fresh.push(
      layer.expanded
        ? await loadLayer(layer, token)
        : { ...layer, id: null, loaded: false, children: [] }
    );
  return fresh;
}
