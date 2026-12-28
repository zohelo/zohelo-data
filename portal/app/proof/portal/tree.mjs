/*
Scenario check of PORT-012: the second catalogue and the old pointer files go; the folder tree works from one list.

Written by the architect before the code. The list is the one behind /api/drive/v3/files. lakehouseTree.ts gets what builds
the tree from the folders (loadLayer, loadTableFiles, the empty tree); lakehouseSlice.ts keeps the state and what a press
does, without lakehouseRelease, lakehouseLanding and refreshes of a release. services/lakehouse/index.ts passes on
downloadLimit instead of the two removed files. Sidebar.tsx loses the panel with the catalogue and its button. Types that
nothing takes any more may stay in types.ts, which is not part of this issue.
*/
import { execFileSync } from "node:child_process";
import { existsSync, readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { APP, Cases, mount, once } from "../browser.mjs";
import { differences, entries, sources, storage, workspace } from "../lakehouse.mjs";

const PROVES = ["portal/app/src/store/slices/lakehouseSlice.ts", "portal/app/src/store/slices/lakehouseTree.ts", "portal/app/src/services/lakehouse/index.ts", "portal/app/src/components/layout/Sidebar.tsx"];

const cases = new Cases();
const screen = once(() => workspace());
const OLD = ["current-release.json", "business-catalog.json", "current-landing.json"];
await cases.same("S-PORT-012-1", "requests at the start => 0 of the three", async () => {
  const asked = (await screen()).requests.map(decodeURIComponent);
  return `${OLD.filter((name) => asked.some((r) => r.includes(name))).length} of the three`;
}, "0 of the three");
await cases.same("S-PORT-012-1", "nor for their folders; the list of tables is not read by the side", async () => {
  const asked = (await screen()).requests.map(decodeURIComponent);
  return asked.filter((r) => /'(releases|bdl-platform|dbw-platform|wdi-platform|eurostat-platform)'|drive\/v3\/catalog/.test(r));
}, []);
await cases.same("S-PORT-012-2", "01_landing => same names, same number", async () => {
  const found = await sources(await screen());
  return [found.join() === "gus_bdl,nbp" ? "same names" : found, found.length === 2 ? "same number" : found.length];
}, ["same names", "same number"]);
await cases.same("S-PORT-012-2", "the other layers, and every action of the tree", async () => differences(await screen()), ["8 actions, 0 differences"]);
await cases.same("S-PORT-012-2", "a table more in the list is a table more in the tree", async () => entries(await (await screen()).fresh({ files: storage({ "04_gold/fact_new/data.csv": "a\n1\n" }) }), "04_gold"), ["dim_area", "fact_new", "fact_prices"]);
await cases.same("S-PORT-012-2", "one list: the files of the second one are gone, and nothing names them", () => {
  const gone = ["services/lakehouse/releaseCatalog.ts", "services/lakehouse/landingCatalog.ts", "components/catalog/CatalogPanel.tsx"].filter((f) => existsSync(join(APP, "src", f)));
  const named = readdirSync(join(APP, "src"), { recursive: true }).filter((f) => /\.tsx?$/.test(f) && /\breleaseCatalog\b|\blandingCatalog\b|CatalogPanel|resolveReleaseCatalog|resolveLandingCatalog/.test(readFileSync(join(APP, "src", f), "utf8")));
  return [gone, named];
}, [[], []]);
await cases.same("S-PORT-012-2", "lakehouseSlice.ts takes the tree from lakehouseTree.ts", () => /from "(\.\/|@\/store\/slices\/)lakehouseTree"/.test(readFileSync(join(APP, "src/store/slices/lakehouseSlice.ts"), "utf8")), true);
await cases.same("S-PORT-012-3", "sha256Hex => found", async () => {
  const { page } = await mount({ entry: `
    import { sha256Hex as moved } from "@/services/lakehouse/downloadLimit";
    import { sha256Hex as passed } from "@/services/lakehouse";
    moved(new TextEncoder().encode("abc")).then((sum) => { document.getElementById("root").textContent = moved === passed && sum.startsWith("ba7816bf") ? "found" : "another one"; });` });
  await page.getByText(/found|another/).waitFor();
  return page.locator("#root").innerText();
}, "found");
await cases.same("S-PORT-012-3", "services/lakehouse passes on downloadLimit, not the two removed files", () => {
  const index = readFileSync(join(APP, "src/services/lakehouse/index.ts"), "utf8");
  return ["downloadLimit", "releaseCatalog", "landingCatalog"].filter((name) => index.includes(`"./${name}"`));
}, ["downloadLimit"]);
await cases.same("S-PORT-012-3", "the portal is built without an error", () => {
  try {
    execFileSync("npx", ["tsc", "-b", "--noEmit"], { cwd: APP, encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] });
    return "0 errors";
  } catch (error) {
    return String(error.stdout).slice(0, 400);
  }
}, "0 errors");
await cases.end();
