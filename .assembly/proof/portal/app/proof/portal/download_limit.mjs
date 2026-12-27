/*
Scenario check of PORT-022: the download limit gets a file of its own.

Written by the architect before the code. downloadLimit.ts gets DOWNLOAD_LIMIT_BYTES, the class DownloadBudget,
createDownloadBudget and sha256Hex, word for word. lakehouseBridge.ts and nativeLandingCatalog.ts take them from
"./downloadLimit". releaseCatalog.ts takes what it needs from there and passes DOWNLOAD_LIMIT_BYTES, DownloadBudget,
createDownloadBudget and sha256Hex on, so that landingCatalog.ts, which is not changed, still finds them.
*/
import { execFileSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { APP, Cases, mount, once } from "../browser.mjs";
import { division } from "../divided.mjs";
import { differences, workspace } from "../lakehouse.mjs";

const PROVES = ["portal/app/src/services/lakehouse/downloadLimit.ts", "portal/app/src/services/lakehouse/releaseCatalog.ts", "portal/app/src/services/lakehouse/lakehouseBridge.ts", "portal/app/src/services/lakehouse/nativeLandingCatalog.ts"];

const FOLDER = "src/services/lakehouse";
const { differences: other, lost, unused } = division(`${FOLDER}/releaseCatalog.ts`, [`${FOLDER}/downloadLimit.ts`]);

/** PORT-012 removes releaseCatalog.ts; from then on the list of the folder passes the names on. */
const OLD = existsSync(join(APP, FOLDER, "releaseCatalog.ts")) ? "@/services/lakehouse/releaseCatalog" : "@/services/lakehouse";

const cases = new Cases();
await cases.same("S-PORT-022-1", "1 table, 1 file => 0 differences", async () => differences(await workspace(), ["shows the rows of a table", "shows an original file as a table"]), ["2 actions, 0 differences"]);
await cases.same("S-PORT-022-1", "every part stands once, word for word, and the new file is used", [other, unused], [[], []]);

const MB = 1024 * 1024;
const page = once(() =>
  mount({
    entry: `
      import * as limit from "@/services/lakehouse/downloadLimit";
      import * as old from "${OLD}";
      import { loadTableIntoDuckDB } from "@/services/lakehouse/lakehouseBridge";
      const names = ["DOWNLOAD_LIMIT_BYTES", "DownloadBudget", "createDownloadBudget", "sha256Hex"];
      window.same = () => names.filter((name) => limit[name] !== undefined && limit[name] === old[name]);
      window.sum = (text) => limit.sha256Hex(new TextEncoder().encode(text));
      window.reserve = (...sizes) => { const budget = limit.createDownloadBudget(); try { sizes.forEach((size, i) => budget.reserve(size, "file " + (i + 1))); return "fits"; } catch (error) { return error.message; } };
      window.consume = (...sizes) => { const budget = limit.createDownloadBudget(); try { sizes.forEach((size, i) => budget.consume(size, "file " + (i + 1))); return budget.consumedBytes; } catch (error) { return error.message; } };
      window.open2 = async (sizes, sha256) => {
        const kept = [];
        const db = { registerFileBuffer: async (path, bytes) => { kept.push(bytes.byteLength); } };
        const answer = { toArray: () => [] };
        const files = sizes.map((size, i) => ({ id: "f" + i, name: "part" + i + ".csv", size, sha256, layer: "03_silver", tableName: "t" }));
        try { await loadTableIntoDuckDB(db, { query: async () => answer }, "t", null, files, "token", "03_silver"); return ["opened", kept]; } catch (error) { return [error.message, kept]; }
      };
      document.getElementById("root").textContent = "ready";`,
    answers: (path) => (path.startsWith("/api/") ? new Response(Buffer.alloc(MB)) : undefined),
  })
);
const run = async (name, ...values) => (await page()).page.evaluate(([n, v]) => window[n](...v), [name, values]);
const SESSION = "The selected release exceeds the 512 MiB browser download limit for this session.";
await cases.same("S-PORT-022-2", "513 MB => stopped at 512 MB", async () => {
  const [why, kept] = await run("open2", [MB, 512 * MB]);
  return [why === SESSION ? "stopped at 512 MB" : why, kept];
}, ["stopped at 512 MB", [MB]]);
await cases.same("S-PORT-022-2", "the border, one file above it, sizes that are none", async () => [await run("reserve", MB, 511 * MB), await run("reserve", MB, 511 * MB + 1), await run("reserve", 513 * MB), await run("reserve", -1)], [
  "fits", SESSION, "file 1 exceeds the per-file download limit of 512 MiB.", "The R2 index did not provide a valid size for file 1.",
]);
await cases.same("S-PORT-022-2", "what was read counts too", async () => [await run("consume", MB, 511 * MB), await run("consume", MB, 512 * MB), await run("consume", 513 * MB)], [
  512 * MB, "R2 downloads exceeded the 512 MiB browser download limit for this session.", "file 1 exceeded the per-file download limit of 512 MiB.",
]);
await cases.same("S-PORT-022-2", "a file with another SHA-256 is refused", async () => [(await run("open2", [MB], "0".repeat(64)))[0], await run("sum", "abc")], ["Downloaded 'part0.csv' does not match its release SHA-256.", "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"]);
await cases.same("S-PORT-022-3", "2 files => 0 matches", () => {
  const files = ["lakehouseBridge.ts", "nativeLandingCatalog.ts"].map((name) => readFileSync(join(APP, FOLDER, name), "utf8"));
  return `${files.length} files, ${files.join("\n").split("\n").filter((line) => /releaseCatalog/.test(line)).length} matches`;
}, "2 files, 0 matches");
await cases.same("S-PORT-022-4", "releaseCatalog.ts passes the names on", async () => [lost, await run("same")], [[], ["DOWNLOAD_LIMIT_BYTES", "DownloadBudget", "createDownloadBudget", "sha256Hex"]]);
await cases.same("S-PORT-022-4", "npm run build => 0 errors", () => {
  try {
    execFileSync("npx", ["tsc", "-b", "--noEmit"], { cwd: APP, encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] });
    return "0 errors";
  } catch (error) {
    return String(error.stdout).slice(0, 400);
  }
}, "0 errors");
await cases.end();
