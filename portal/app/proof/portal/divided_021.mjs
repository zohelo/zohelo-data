/*
Scenario check of PORT-021: LakehouseExplorer.tsx is divided, nothing it does changes.

Written by the architect before the code. LayerTree.tsx draws the layers with their tables and files, layerActions.ts holds
what a press does (open a table, a file, a layer, an original file). LandingFiles.tsx draws the original files of Landing,
FileDetails.tsx what is known about one of them. LakehouseExplorer.tsx stays the default export, puts
them together and is the only one that other programs take. No file has more than 500 lines.
*/
import { readFileSync, existsSync } from "node:fs";
import { join } from "node:path";
import { APP, Cases, once } from "../browser.mjs";
import { differences, workspace } from "../lakehouse.mjs";

const PROVES = ["portal/app/src/components/explorer/LakehouseExplorer.tsx", "portal/app/src/components/explorer/LayerTree.tsx", "portal/app/src/components/explorer/layerActions.ts", "portal/app/src/components/explorer/LandingFiles.tsx", "portal/app/src/components/explorer/FileDetails.tsx"];

const FILES = ["LakehouseExplorer.tsx", "LayerTree.tsx", "LandingFiles.tsx", "FileDetails.tsx", "layerActions.ts"];
const text = (name) => (existsSync(join(APP, "src/components/explorer", name)) ? readFileSync(join(APP, "src/components/explorer", name), "utf8") : undefined);
const takes = (name, part) => new RegExp(`from "(\\./|@/components/explorer/)${part}"`).test(text(name) ?? "");
const screen = once(() => workspace());

const cases = new Cases();
await cases.same("S-PORT-021-1", "8 actions => 0 differences", async () => differences(await screen()), ["8 actions, 0 differences"]);
await cases.same("S-PORT-021-1", "the parts are used", () => [takes("LakehouseExplorer.tsx", "LayerTree"), FILES.slice(0, 3).some((name) => takes(name, "layerActions"))], [true, true]);
await cases.same("S-PORT-021-1", "a layer that cannot be read says so and can be asked again", async () => {
  const other = await (await screen()).fresh({ answers: (path) => (/02_bronze/.test(decodeURIComponent(path)) ? new Response('{"error":{}}', { status: 503 }) : undefined) });
  return [(await other.text()).includes("nbp_rates"), await other.page.getByRole("button", { name: "Collapse 04_gold" }).count(), await other.page.getByTitle("Refresh Cloudflare R2 lakehouse").isEnabled()];
}, [false, 0, true]);
await cases.same("S-PORT-021-2", "all names => all found", async () => {
  const file = text("LakehouseExplorer.tsx") ?? "";
  if (!/export default function LakehouseExplorer\b|export default LakehouseExplorer\b/.test(file)) return "LakehouseExplorer is not the default export";
  if (text("LayerTree.tsx") === undefined || text("layerActions.ts") === undefined) return "not divided";
  const { fresh } = await screen();
  return (await (await fresh()).page.getByText("Lakehouse (Cloudflare R2)").count()) ? "all found" : "the tree is not shown";
}, "all found");
await cases.same("S-PORT-021-3", "longest => 500 or fewer", () => {
  const long = FILES.map((name) => [name, text(name)?.trimEnd().split("\n").length]).filter(([, lines]) => lines === undefined || lines > 500);
  return long.length ? long.map(([name, lines]) => `${name}: ${lines ?? "missing"}`).join(", ") : "500 or fewer";
}, "500 or fewer");
await cases.end();
