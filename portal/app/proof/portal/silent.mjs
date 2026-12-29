/*
Scenario check of PORT-027: the check refuses messages for developers in the portal.

Written by the architect before the code. eslint.config.js gets one more part after the ones of today, so that these stay
as they are:   { files: ["src/**\/*.{ts,tsx}"], rules: { "no-console": ["error", { allow: ["warn", "error"] }], "no-debugger": "error" } }
(without the backslash). When a line of today breaks one of the two rules, that line goes; no exception is written.
*/
import { spawnSync } from "node:child_process";
import { APP, Cases } from "../browser.mjs";

const PROVES = ["portal/app/eslint.config.js"];

/** The faults that eslint finds in a text as if it were this file, and how it ends. */
function lint(text, path = "src/probe.ts") {
  const run = spawnSync("npx", ["eslint", "--format", "json", "--stdin", "--stdin-filename", path], { cwd: APP, input: text, encoding: "utf8" });
  if (!run.stdout.startsWith("[")) throw new Error(`${run.stdout}${run.stderr}`.slice(-500));
  const [{ messages }] = JSON.parse(run.stdout);
  return [`code ${run.status}`, ...messages.map((m) => `${m.severity === 2 ? "error" : "warning"} "${m.ruleId}"`)].join(", ");
}

const cases = new Cases();
for (const kind of ["info", "log", "debug"])
  await cases.same("S-PORT-027-1", `console.${kind}("x")`, () => lint(`console.${kind}("x");\n`), 'code 1, error "no-console"');
await cases.same("S-PORT-027-1", "in a component", () => lint('console.info("x");\n', "src/shell/probe.tsx"), 'code 1, error "no-console"');
await cases.same("S-PORT-027-1", "debugger", () => lint("debugger;\n"), 'code 1, error "no-debugger"');
for (const kind of ["error", "warn"]) await cases.same("S-PORT-027-1", `console.${kind}("x")`, () => lint(`console.${kind}("x");\n`), "code 0");
await cases.same("S-PORT-027-1", "the rules of today still hold", () => lint("const left = 1;\n"), 'code 1, error "@typescript-eslint/no-unused-vars"');
await cases.same("S-PORT-027-1", "npm run lint for the whole portal", () => {
  const run = spawnSync("npm", ["run", "lint"], { cwd: APP, encoding: "utf8" });
  const faults = run.stdout.split("\n").filter((line) => /^\s+\d+:\d+\s+error/.test(line));
  const exceptions = spawnSync("grep", ["-rnE", "eslint-disable.*no-(console|debugger)", "src"], { cwd: APP, encoding: "utf8" }).stdout;
  return [`code ${run.status}`, ...faults, exceptions];
}, ["code 0", ""]);
await cases.end();
