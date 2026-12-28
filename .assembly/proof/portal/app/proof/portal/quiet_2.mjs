/*
Scenario check of PORT-055: the portal writes nothing about its inner work into the console.

Written by the architect before the code. Only the calls of console.debug, console.info and console.log go, with a variable,
a branch or a part of a "catch" that served nothing else. What happens around them stays as it is; warnings and errors stay.
What the engine of the database writes by itself (its program duckdb-...worker) is not of the portal and does not count.
*/
import { readFileSync, readdirSync } from "node:fs";
import { join, relative } from "node:path";
import { APP, Cases } from "../browser.mjs";

const PROVES = ["portal/app/src/services/persistence/cleanup.ts", "portal/app/src/services/persistence/systemDb.ts"];

const cases = new Cases();
await cases.same("S-PORT-055-2", "console.debug, console.info, console.log in cleanup.ts and systemDb.ts", () => {
  const files = readdirSync(join(APP, "src"), { recursive: true, withFileTypes: true }).filter((f) => ["cleanup.ts", "systemDb.ts"].includes(f.name) && /\.(tsx?|jsx?)$/.test(f.name));
  return files.flatMap((f) => {
    const path = join(f.parentPath, f.name);
    const lines = readFileSync(path, "utf8").split("\n");
    return lines.flatMap((line, n) => (/\bconsole\s*\??\.\s*(debug|info|log)\b/.test(line.replace(/^\s*(\/\/|\*).*/, "")) ? [`${relative(APP, path)}, line ${n + 1}`] : []));
  });
}, []);
await cases.end();
