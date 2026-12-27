/*
Scenario check of PORT-024: the server loads the counter.

Written by the architect before the code. One line is added to portal/worker/src/index.js:

  import "./catalogue/count.js";

Loading that file registers the counter with access/after.js (.assembly/agreed/portal/worker/src/). The door calls what is
registered there. Both stand in one program on Cloudflare, so the door itself is not changed. No answer changes.
*/
import { cpSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const PROVES = ["portal/worker/src/index.js"];
const SRC = fileURLToPath(new URL("../../src", import.meta.url));

/** The server as it is, with stand-ins for the counter and the list of the door. */
async function server() {
  const folder = mkdtempSync(join(tmpdir(), "server-"));
  cpSync(SRC, folder, { recursive: true });
  mkdirSync(join(folder, "catalogue"), { recursive: true });
  mkdirSync(join(folder, "access"), { recursive: true });
  writeFileSync(join(folder, "package.json"), '{"type": "module"}');
  writeFileSync(join(folder, "access/after.js"), "export const all = []; export const register = (counter) => all.push(counter);");
  writeFileSync(join(folder, "catalogue/count.js"), 'import { register } from "../access/after.js"; register(() => undefined);');
  try {
    const { default: api } = await import(pathToFileURL(join(folder, "index.js")).href);
    const { all } = await import(pathToFileURL(join(folder, "access/after.js")).href);
    return { api, registered: all.length };
  } finally {
    rmSync(folder, { recursive: true, force: true });
  }
}

let count = 0;
let failed = 0;
async function same(scenario, words, find, expected) {
  count += 1;
  const found = await find().catch((error) => `broke: ${error.message.split("\n")[0]}`);
  const right = JSON.stringify(found) === JSON.stringify(expected);
  if (!right) failed += 1;
  console.log(`${right ? "ok" : "FAILED"} ${scenario} ${words}`);
  if (!right) console.log(`  expected ${JSON.stringify(expected)}, found ${JSON.stringify(found)}`);
}

await same("S-PORT-024-1", "the server is loaded => 1 counter registered", async () => `${(await server()).registered} counter registered`, "1 counter registered");
await same("S-PORT-024-1", "a published file is answered as before", async () => {
  const { api, registered } = await server();
  const body = '{"value":5.5}';
  const LAKEHOUSE = { get: async (key) => (key === "06_published/v1/kpi/wages/latest.json" ? { body, httpEtag: '"1"', writeHttpMetadata() {} } : null) };
  const request = new Request("https://data.zohelo.com/api/published/v1/kpi/wages/latest.json", { headers: { "cf-access-authenticated-user-email": "owner@example.com" } });
  const answer = await api.fetch(request, { LAKEHOUSE, PORTAL_SIGNIN_ALLOWED_EMAILS: "owner@example.com" });
  return [registered, answer.status, await answer.text()];
}, [1, 200, '{"value":5.5}']);
console.log(`${count} cases, ${failed} failed`);
process.exitCode = failed ? 1 : 0;
