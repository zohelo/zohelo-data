/*
Scenario check of PORT-056: the portal writes nothing about its inner work into the console.

Written by the architect before the code. Only the calls of console.debug, console.info and console.log go, with a variable,
a branch or a part of a "catch" that served nothing else. What happens around them stays as it is; warnings and errors stay.
What the engine of the database writes by itself (its program duckdb-...worker) is not of the portal and does not count.
*/
import { readFileSync, readdirSync } from "node:fs";
import { join, relative } from "node:path";
import { APP, Cases, portal } from "../browser.mjs";

const PROVES = ["portal/app/src/store/slices/duckdbSlice.ts", "portal/app/src/store/slices/querySlice.ts"];

const KINDS = ["log", "info", "debug"];

const cases = new Cases();
await cases.same("S-PORT-056-2", "console.debug, console.info, console.log in portal/app/src", () => {
  const files = readdirSync(join(APP, "src"), { recursive: true, withFileTypes: true }).filter((f) => f.isFile() && /\.(tsx?|jsx?)$/.test(f.name));
  return files.flatMap((f) => {
    const path = join(f.parentPath, f.name);
    const lines = readFileSync(path, "utf8").split("\n");
    return lines.flatMap((line, n) => (/\bconsole\s*\??\.\s*(debug|info|log)\b/.test(line.replace(/^\s*(\/\/|\*).*/, "")) ? [`${relative(APP, path)}, line ${n + 1}`] : []));
  });
}, []);
await cases.same("S-PORT-056-1", 'the portal is opened and "select 1" runs => 0 of log, info, debug', async () => {
  const { page } = await portal({ visit: "/sql" });
  const told = [];
  page.on("console", (message) => KINDS.includes(message.type()) && !/\/duckdb-[^/]*worker/.test(message.location().url) && told.push(`${message.type()}: ${message.text().slice(0, 90)}`));
  await page.reload();
  await page.getByRole("button", { name: "New tab" }).waitFor({ timeout: 60000 });
  if (!(await page.locator(".monaco-editor:visible").count())) await page.getByRole("button", { name: /New SQL query/ }).click();
  await page.locator(".monaco-editor:visible").first().click();
  await page.keyboard.press("ControlOrMeta+A");
  await page.keyboard.insertText("select 41 + 1 as answer");
  await page.getByRole("button", { name: "Run Query" }).click();
  await page.getByRole("cell", { name: "42", exact: true }).first().waitFor({ timeout: 30000 });
  return told;
}, []);
await cases.end();
