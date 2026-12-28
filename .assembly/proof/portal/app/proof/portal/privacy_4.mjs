/*
Scenario check of PORT-060: a page says what is kept about its reader.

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
import { at } from '../worlds/portal_privacy.mjs';

const PROVES = ["portal/app/src/guide/page.tsx"];

const cases = new Cases();

await cases.same("S-PORT-060-1", "not in the menu; the guide links to it at its end", async () => {
  const { page } = await at("/guide");
  const link = page.locator("main").getByRole("link", { name: "Privacy", exact: true });
  await link.waitFor();
  const last = await page.locator("main").getByRole("link").last().innerText();
  return [await page.getByRole("navigation", { name: "Pages" }).getByRole("link", { name: "Privacy" }).count(), await link.getAttribute("href"), last];
}, [0, "/privacy", "Privacy"]);

await cases.end();
