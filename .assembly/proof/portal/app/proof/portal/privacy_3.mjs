/*
Scenario check of PORT-059: a page says what is kept about its reader.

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
import { Cases } from "../browser.mjs";
import { holds, kept } from '../worlds/portal_privacy.mjs';

const PROVES = ["portal/app/src/privacy/browser.ts", "portal/app/src/privacy/page.tsx"];

const cases = new Cases();

await cases.same("S-PORT-059-2", "2 saved queries, 1 setting, 1 file => nothing left, then the page is loaded again", async () => {
  const { page, box, screen } = await kept();
  await page.evaluate(() => (window.same = true));
  await box.getByRole("button", { name: "Delete", exact: true }).click();
  await page.getByRole("status").getByText("Deleted.").waitFor({ timeout: 15000 });
  const left = await holds(page);
  await page.waitForFunction(() => !window.same, undefined, { timeout: 10000 });
  await page.getByRole("table").waitFor();
  return [left, new URL(page.url()).pathname, screen.errors];
}, [{ local: 0, session: 0, databases: [], files: [] }, "/privacy", []]);
await cases.same("S-PORT-059-3", '"Cancel" => 2 saved queries', async () => {
  const { page, box } = await kept();
  await box.getByRole("button", { name: "Cancel", exact: true }).click();
  await box.waitFor({ state: "hidden" });
  const count = await page.evaluate(
    () =>
      new Promise((done) => {
        const asked = indexedDB.open("duck-ui-persistence");
        asked.onsuccess = () => {
          const all = asked.result.transaction("saved_queries").objectStore("saved_queries").getAll();
          all.onsuccess = () => (asked.result.close(), done(all.result.filter((q) => /^Query number/.test(q.name)).length));
        };
      })
  );
  const { local, files } = await holds(page);
  return [`${count} saved queries`, local > 0, files, await page.getByText("Deleted.").count()];
}, ["2 saved queries", true, ["own.db"], 0]);
await cases.end();
