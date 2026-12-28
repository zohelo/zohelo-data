/*
Scenario check of PORT-029: the store of folders lets the browser delete it.

Written by the architect before the code. openDatabase in src/lib/fileSystem/index.ts gives its database a handler: onversionchange
closes it, as src/services/persistence/fallback.ts does. Without it the browser waits for ever with deleting the database.
*/
import { Cases, mount } from "../browser.mjs";

const PROVES = ["portal/app/src/lib/fileSystem/index.ts"];

const cases = new Cases();
await cases.same("S-PORT-029-5", "the store is open and is deleted => gone", async () => {
  const { page } = await mount({ entry: 'import { fileSystemService } from "@/lib/fileSystem"; Object.assign(window, { fileSystemService });' });
  await page.waitForFunction(() => window.fileSystemService);
  return page.evaluate(async () => {
    await window.fileSystemService.init();
    const before = (await indexedDB.databases()).map((d) => d.name);
    const ended = await new Promise((done) => {
      const asked = indexedDB.deleteDatabase("duck-ui-filesystem");
      asked.onsuccess = () => done("gone");
      asked.onerror = () => done("refused");
      setTimeout(() => done("the browser waits"), 4000);
    });
    return [before.includes("duck-ui-filesystem"), ended];
  });
}, [true, "gone"]);
await cases.end();
