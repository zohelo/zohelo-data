/*
Scenario check of KITS-019: the same dataset again.

Written by the architect before the code. The names stand in .assembly/agreed/portal/app/src/kit/address.ts; the parts of the explorer are
stand-ins from portal/app/proof/kit.mjs. The page keeps the choice in its address, without a new entry in the history for every click, and
opens it from there. After "Save dataset" the address also holds the date of the data that were saved, and the browser keeps the values of
the saved table under the address without that date (in its own storage on this machine, never on a server).

When a kit with a date in its address is saved and the data are of another date, the page says, and the file "changes.txt" in the kit too:
  "data of 25 Jan 2027, before: 23 Dec 2026. 3 values differ."          a value that is new, gone or changed counts
  "data of 25 Jan 2027, before: 23 Dec 2026. The earlier values are not in this browser, so they were not compared."
With data of the same date there is no such file, and nothing in the kit says when it was saved.
*/
import { Cases, mount, once } from "../browser.mjs";
import { made, openKit } from "../kit.mjs";

const PROVES = ["portal/app/src/kit/page.tsx", "portal/app/src/kit/address.ts"];

const three = "S-KITS-019-3";
const DECEMBER = "2026-12-27T10:00:00Z";
const JANUARY = "2027-01-27T10:00:00Z";

/** A kit that was saved in December. */
async function december() {
  const kit = await openKit(made(), { now: DECEMBER });
  await kit.choose(["Unemployment rate", "Average wage", "Live births"], "voivodeship", 2016, 2025);
  const chosen = await kit.choice();
  const before = kit.address();
  const file = await kit.save();
  await kit.page.waitForURL((url) => url.search.includes("2026-12-23")).catch(() => undefined);
  return { kit, chosen, before, file, address: kit.address() };
}
const first = once(december);

const parts = once(async () => {
  const { page } = await mount({ entry: `import * as program from "@/kit/address"; Object.assign(window, { program });` });
  await page.waitForFunction(() => window.program);
  return (choice) => page.evaluate((c) => window.program.fromAddress(window.program.toAddress(c)), choice);
});

const cases = new Cases();

await cases.same(three, "no change", async () => {
  const { kit, address } = await december();
  await kit.visit(address, JANUARY);
  await kit.says("3 of 160 rows");
  const second = await kit.save();
  await kit.visit(address, "2027-02-27T10:00:00Z");
  await kit.says("3 of 160 rows");
  const third = await kit.save();
  if (third.files["changes.txt"] !== undefined) return "it names a change";
  return second.sha === third.sha ? "same SHA-256" : "another file";
}, "same SHA-256");
await cases.same(three, "also the first one", async () => {
  const { kit, address, file } = await december();
  await kit.visit(address, JANUARY);
  await kit.says("3 of 160 rows");
  const second = await kit.save();
  return second.sha === file.sha ? "same SHA-256" : "another file";
}, "same SHA-256");
await cases.end();
