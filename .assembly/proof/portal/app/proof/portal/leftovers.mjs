/*
Scenario check of PORT-011: the tab for old reviews and the import from an internet address go.

Written by the architect before the code.

  FileImporter.tsx    the window "Import Data" offers one way under the heading "From this computer": no tabs, no address, no query
                      (a query with CREATE TABLE does that in the editor). What it does with files stays as it is. It draws;
                      importLocal.ts checks a file, names its table and imports it. Neither has more than 1,000 lines.
  WorkspaceTabs.tsx   without ReviewDecisionsTab and without tabs of the type "review"
  tabSlice.ts         createTab opens nothing for the type "review", which an old link or a saved workspace may still name; the
                      tab that is open stays open. The word stays in store/types.ts, which is not part of this issue.
*/
import { existsSync, readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { APP, Cases, mount, once } from "../browser.mjs";
import { rows, workspace } from "../lakehouse.mjs";

const PROVES = ["portal/app/src/components/explorer/FileImporter.tsx", "portal/app/src/components/explorer/importLocal.ts", "portal/app/src/components/workspace/WorkspaceTabs.tsx", "portal/app/src/store/slices/tabSlice.ts"];

const cases = new Cases();
const first = once(() => workspace());
/** The window to import a file, on a workspace of its own. */
const opened = async () => {
  const screen = await (await first()).fresh();
  await screen.page.locator("button:has(svg.lucide-ellipsis-vertical)").first().click();
  await screen.page.getByRole("menuitem", { name: "Import Data" }).click();
  const box = screen.page.getByRole("dialog");
  await box.getByText("Select Files").waitFor();
  return { screen, box };
};
const src = (name) => readFileSync(join(APP, "src", name), "utf8");
const TEN = `id,name\n${Array.from({ length: 10 }, (_, i) => `${i + 1},n${i + 1}`).join("\n")}\n`;
const give = (box, name, text) => box.locator("input[type=file]").setInputFiles([{ name, mimeType: "text/csv", buffer: Buffer.from(text) }]);
/** Runs a query in the editor and gives the cells of the result. */
const query = async (screen, sql) => {
  const { page } = screen;
  if (!(await page.locator(".monaco-editor:visible").count())) await page.getByRole("button", { name: /New SQL query/ }).click();
  await page.locator(".monaco-editor:visible").first().click();
  await page.keyboard.press("Control+a");
  await page.keyboard.insertText(sql);
  await page.waitForTimeout(200);
  await page.getByRole("button", { name: "Run Query" }).click();
  return rows(screen);
};

await cases.same("S-PORT-011-1", 'import window => 1 way: "From this computer"', async () => {
  const { box } = await opened();
  const ways = [...(await box.getByRole("tab").allInnerTexts()), ...(await box.getByRole("heading", { name: /^From / }).allInnerTexts())];
  return `${ways.length} way: ${ways.map((w) => `"${w}"`).join(", ")}`;
}, '1 way: "From this computer"');
await cases.same("S-PORT-011-1", "no field for an address or a query", async () => (await opened()).box.getByRole("textbox").count(), 0);
await cases.same("S-PORT-011-2", 'search "ReviewDecisions" => 0 matches', () => {
  const files = readdirSync(join(APP, "src"), { recursive: true }).filter((f) => /\.tsx?$/.test(f));
  return `${files.filter((f) => /ReviewDecisions|businessReview/.test(src(f))).length} matches`;
}, "0 matches");
await cases.same("S-PORT-011-2", "nothing of the import from an address, and no file of the reviews", () => {
  const parts = ["components/explorer/FileImporter.tsx", "components/explorer/importLocal.ts"].map((f) => (existsSync(join(APP, "src", f)) ? src(f) : `${f} is missing: stageRemoteTextFile`)).join("\n");
  return [parts.match(/stageRemoteTextFile|https?:|From URL|urlInput|From Query|queryInput/gi) ?? [], ["components/workspace/ReviewDecisionsTab.tsx", "lib/businessReview.ts", "lib/businessReviewStore.ts"].filter((f) => existsSync(join(APP, "src", f)))];
}, [[], []]);
await cases.same("S-PORT-011-2", "an old link to the reviews opens nothing and breaks nothing", async () => {
  const { page } = await mount({ entry: `
    import { useDuckStore } from "@/store";
    const before = useDuckStore.getState().activeTabId;
    useDuckStore.getState().createTab("review", "", "Saved project input");
    const after = useDuckStore.getState();
    after.createTab("sql", "select 1", "Mine");
    const { tabs, activeTabId } = useDuckStore.getState();
    document.getElementById("root").textContent = JSON.stringify([before === after.activeTabId, tabs.map((t) => t.type), tabs.find((t) => t.id === activeTabId).title]);` });
  return JSON.parse(await page.locator("#root").innerText());
}, [true, ["home", "sql"], "Mine"]);

/** Names the files, presses import and waits for the end. */
const imported = async (box, count = 1) => {
  await box.getByRole("button", { name: `Import ${count} File${count > 1 ? "s" : ""}` }).click();
  await box.page().getByText(/Successfully|imported/i).first().waitFor();
};
await cases.same("S-PORT-011-3", "10 rows => 10 rows", async () => {
  const { screen, box } = await opened();
  await box.getByRole("heading", { name: "From this computer" }).waitFor();
  await give(box, "ten rows.csv", TEN);
  const name = await box.getByLabel("Table Name").inputValue();
  await imported(box);
  await screen.page.keyboard.press("Escape");
  const [[count, last]] = await query(screen, "select count(*) as c, max(name) as m from ten_rows");
  return [name, `${count} rows`, last];
}, ["ten_rows", "10 rows", "n9"]);
await cases.same("S-PORT-011-3", "another name, and two files at once", async () => {
  const { screen, box } = await opened();
  await box.locator("input[type=file]").setInputFiles(["one", "two"].map((n, i) => ({ name: `${n}.csv`, mimeType: "text/csv", buffer: Buffer.from(TEN.split("\n").slice(0, 3 + i).join("\n")) })));
  await box.getByLabel("Table Name").first().fill("first_one");
  await imported(box, 2);
  await screen.page.waitForTimeout(500);
  await screen.page.keyboard.press("Escape");
  return query(screen, "select (select count(*) from first_one) as a, (select count(*) from two) as b");
}, [["2", "3"]]);
await cases.same("S-PORT-011-3", "a wrong kind of file and a wrong name are refused", async () => {
  const { screen, box } = await opened();
  await give(box, "letter.docx", "x");
  await screen.page.waitForTimeout(300);
  const offered = await box.getByRole("button", { name: /^Import \d/ }).count();
  await give(box, "good.csv", TEN);
  await box.getByLabel("Table Name").fill("not good");
  return [offered, await box.getByText("Table name can only contain letters, numbers, and underscores").count()];
}, [0, 1]);
await cases.same("S-PORT-011-3", "the window takes the work from importLocal.ts", () => /from "(\.\/|@\/components\/explorer\/)importLocal"/.test(src("components/explorer/FileImporter.tsx")), true);
await cases.end();
