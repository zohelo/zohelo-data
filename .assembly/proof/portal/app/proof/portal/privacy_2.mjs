/*
Scenario check of PORT-058: a page says what is kept about its reader.

Written by the architect before the code. The parts:

  src/privacy/page.tsx    export const page = { address: "/privacy", name: "Privacy" }   without a field menu. <h1>Privacy</h1>; one <table>
                          with the heads  What | Where | How long | What for | How it is deleted  and the rows  Your account | Your sign-ins |
                          What this browser keeps . Below it these sentences, each as it stands:
                            The portal counts reads by table and kind of reader, never by person.
                            It sets no cookie apart from the one of the sign-in.
                            Nothing goes to others.
                          Then the button "Delete what this browser keeps", and the links "What is kept about all other persons"
                          (https://github.com/zohelo/zohelo-data/blob/main/docs/privacy.md) and "Licences" (/licences.txt, an <a>, because it is a file).
                          The button opens a dialog (role alertdialog or dialog) with "Delete" and "Cancel". After "Delete" everything is
                          emptied; then an element with role="status" says "Deleted.", and 3 seconds later the page is loaded again.
  src/privacy/browser.ts  export async function deleteAll(): Promise<void>
                          Local storage, session storage, all of indexedDB.databases(), all entries of navigator.storage.getDirectory()
                          (removeEntry with recursive). It is ready when every database is gone (onsuccess); a browser without
                          one of these functions skips that part.
  src/lib/fileSystem/index.ts   openDatabase gives its database a handler: onversionchange closes it.
  src/guide/page.tsx      at its end the Link "Privacy" to /privacy, outside of the parts.
*/
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { Cases, ROOT, barriers, plain } from "../browser.mjs";
import { HEADS, TOLD, at, privacy } from '../worlds/portal_privacy.mjs';

const PROVES = ["portal/app/src/privacy/page.tsx"];

const cases = new Cases();

await cases.same("S-PORT-058-1", "table => 3 rows, 5 columns, no empty cell", async () => {
  const { page } = await privacy();
  const heads = (await page.getByRole("columnheader").allInnerTexts()).map(plain);
  const rows = await page.locator("main table tbody tr").evaluateAll((all) => all.map((row) => [...row.cells].map((cell) => cell.innerText.trim())));
  return [heads, rows.map((row) => row[0]), rows.filter((row) => row.length !== 5 || row.some((cell) => !cell)).length];
}, [HEADS, ["Your account", "Your sign-ins", "What this browser keeps"], 0]);
await cases.same("S-PORT-058-1", "the three sentences below the table", async () => {
  const text = plain(await (await privacy()).page.locator("main").innerText());
  return TOLD.filter((sentence) => !text.includes(sentence));
}, []);

await cases.same("S-PORT-058-4", "/licences.txt", async () => {
  const { page } = await privacy();
  const link = page.locator("main").getByRole("link", { name: "Licences", exact: true });
  const address = await link.getAttribute("href");
  const answer = await page.evaluate(async (to) => {
    const got = await fetch(to);
    return [got.status, await got.text()];
  }, address);
  return [address, answer[0], /^react\b/m.test(answer[1])];
}, ["/licences.txt", 200, true]);
await cases.same("S-PORT-058-4", "docs/privacy.md", async () => {
  const address = await (await privacy()).page.getByRole("link", { name: "What is kept about all other persons" }).getAttribute("href");
  const file = address.replace("https://github.com/zohelo/zohelo-data/blob/main/", "");
  return [file, existsSync(join(ROOT, file)) && readFileSync(join(ROOT, file), "utf8").length > 500];
}, ["docs/privacy.md", true]);
await cases.same("S-PORT-058-1", "axe-core on /privacy, also at 390 pixels", async () => barriers(await at("/privacy"), 390), []);
await cases.end();
