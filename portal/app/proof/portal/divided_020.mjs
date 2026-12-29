/*
Scenario check of PORT-020: nativeLandingCatalog.ts is divided, nothing it does changes.

Written by the architect before the code. landingFolders.ts gets what lists the folders and files of 01_landing and scans
their metadata; nativeLandingCatalog.ts keeps the preview of a file and passes every name on that it gave to others before.
Every part of the program stands once, word for word; only `export` may be put in front.
*/
import { Cases, once } from "../browser.mjs";
import { division } from "../divided.mjs";
import { differences, workspace } from "../lakehouse.mjs";

const PROVES = ["portal/app/src/services/lakehouse/nativeLandingCatalog.ts", "portal/app/src/services/lakehouse/landingFolders.ts"];

const FOLDER = "src/services/lakehouse";
const { differences: other, lost, long, unused } = division(`${FOLDER}/nativeLandingCatalog.ts`, [`${FOLDER}/landingFolders.ts`]);
const screen = once(() => workspace());

const cases = new Cases();
await cases.same("S-PORT-020-1", "every part stands once, word for word", other, []);
await cases.same("S-PORT-020-1", "the new file is there and used", unused, []);
await cases.same("S-PORT-020-1", "0 differences in the portal", async () => differences(await screen(), ["opens the original files and copies a path", "shows an original file as a table", "lists the original files of a source as a table"]), ["3 actions, 0 differences"]);
await cases.same("S-PORT-020-2", "all names => all found", () => (unused.length ? "not divided" : lost.length ? `not found: ${lost.join(", ")}` : "all found"), "all found");
await cases.same("S-PORT-020-3", "longest => 500 or fewer", () => (long.length ? long.join(", ") : "500 or fewer"), "500 or fewer");
await cases.end();
