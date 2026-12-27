/*
Scenario check of ACCESS-012: the door loads the counter.

Written by the architect before the code. One line is added to portal/app/functions/_middleware.js:

  import "../../worker/src/catalogue/count.js";

Loading that file registers the counter with worker/src/access/after.js, which the door already calls after an allowed
request. Nothing else changes.
*/
import { cpSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const PROVES = ["portal/app/functions/_middleware.js"];
const DOOR = fileURLToPath(new URL("../../../app/functions/_middleware.js", import.meta.url));

/** The door beside stand-ins: every pass "good" is right, and the list of the door calls what is registered. */
async function door() {
  const folder = mkdtempSync(join(tmpdir(), "door-"));
  const put = (path, text) => {
    mkdirSync(join(folder, path, ".."), { recursive: true });
    writeFileSync(join(folder, path), text);
  };
  put("package.json", '{"type": "module"}');
  put("worker/src/access/pass.js", `export const verifyPass = async (request) => request.headers.get("pass") === "good" ? { ok: true } : { ok: false, status: 401, message: "no" };`);
  put("worker/src/access/after.js", `export const all = [];
    export const register = (counter) => { if (!all.includes(counter)) all.push(counter); };
    export const readerOf = () => "portal";
    export const tell = (context) => { for (const counter of all) context.waitUntil(counter(new URL(context.request.url).pathname, readerOf(context.request), context.env)); };`);
  put("worker/src/catalogue/count.js", `import { register } from "../access/after.js"; register(async (address, reader, env) => env.counted.push(address));`);
  mkdirSync(join(folder, "app/functions"), { recursive: true });
  cpSync(DOOR, join(folder, "app/functions/_middleware.js"));
  try {
    const { onRequest } = await import(pathToFileURL(join(folder, "app/functions/_middleware.js")).href);
    const { all } = await import(pathToFileURL(join(folder, "worker/src/access/after.js")).href);
    return { onRequest, registered: all.length };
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

await same("S-ACCESS-012-1", "the door is loaded => 1 counter registered", async () => `${(await door()).registered} counter registered`, "1 counter registered");
await same("S-ACCESS-012-1", "a right and a wrong pass are answered as before", async () => {
  const { onRequest, registered } = await door();
  const answers = [];
  for (const pass of ["good", "bad"]) {
    const answer = await onRequest({ request: new Request("https://data.zohelo.com/api/x", { headers: { pass } }), env: { counted: [] }, waitUntil() {}, next: async () => new Response("the page") });
    answers.push(`${answer.status} ${await answer.text()}`);
  }
  return [registered, ...answers];
}, [1, "200 the page", "401 no"]);
console.log(`${count} cases, ${failed} failed`);
process.exitCode = failed ? 1 : 0;
