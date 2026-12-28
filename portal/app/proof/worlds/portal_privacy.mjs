/*
What the checks of PORT-029 and its other parts build: the given data and how a page is read.

Written by the architect before the code; it holds no case itself.
*/

import { once, portal } from "../browser.mjs";
export const HEADS = ["What", "Where", "How long", "What for", "How it is deleted"];
export const TOLD = ["The portal counts reads by table and kind of reader, never by person.", "It sets no cookie apart from the one of the sign-in.", "Nothing goes to others."];
export const first = once(() => portal({ visit: "/privacy" }));
export const at = async (visit) => (await first()).again({ visit });
export const privacy = once(async () => {
  const screen = await at("/privacy");
  await screen.page.getByRole("table").waitFor();
  return screen;
});

/** The workspace was opened first; the browser keeps 2 saved queries, a setting and a file. The page was reached by links. */
export async function kept() {
  const screen = await at("/sql");
  const { page } = screen;
  await page.getByRole("button", { name: "New tab" }).waitFor({ timeout: 60000 });
  await page.evaluate(async () => {
    localStorage.setItem("vite-ui-theme", "dark");
    sessionStorage.setItem("note", "x");
    const folder = await navigator.storage.getDirectory();
    await folder.getFileHandle("own.db", { create: true });
    await new Promise((done, broke) => {
      const asked = indexedDB.open("duck-ui-persistence");
      asked.onerror = () => broke(asked.error);
      asked.onsuccess = () => {
        const work = asked.result.transaction("saved_queries", "readwrite");
        for (const n of [1, 2])
          work.objectStore("saved_queries").put({ id: `q${n}`, profile_id: "before", name: `Query number ${n}`, sql_text: `select ${n}`, description: null, tags: null, folder: "default", created_at: "2026-12-01T10:00:00Z", updated_at: "2026-12-01T10:00:00Z" });
        work.oncomplete = () => (asked.result.close(), done());
      };
    });
  });
  // the page changes without a new load, so that the stores of the portal stay open
  await page.evaluate(() => {
    history.pushState(null, "", "/privacy");
    dispatchEvent(new PopStateEvent("popstate", { state: null }));
  });
  await page.getByRole("button", { name: "Delete what this browser keeps" }).click();
  return { screen, page, box: page.locator('[role="alertdialog"], [role="dialog"]') };
}
/** What the browser keeps for this address. */
export const holds = (page) =>
  page.evaluate(async () => {
    const files = [];
    for await (const name of (await navigator.storage.getDirectory()).keys()) files.push(name);
    return { local: localStorage.length, session: sessionStorage.length, databases: (await indexedDB.databases()).map((d) => d.name), files };
  });
