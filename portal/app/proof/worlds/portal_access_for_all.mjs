/*
What the checks of PORT-014 and its other parts build: the given data and how a page is read.

Written by the architect before the code; it holds no case itself.
*/

import { spawn } from "node:child_process";
import { cpSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { APP, browser, built, launched } from "../browser.mjs";

/** Runs the accessibility check on a built portal and gives how it ended with its report. */
export async function a11y(folder, dir = join(APP, "a11y")) {
  const report = join(mkdtempSync(join(tmpdir(), "a11y-")), "report.json");
  // The check starts Chromium by itself; it gets the one that this machine has, and a second try.
  const start = `import { chromium } from ${JSON.stringify(import.meta.resolve("playwright"))}; const launch = chromium.launch.bind(chromium); const how = ${JSON.stringify({ ...launched.chromium, timeout: 20000 })}; chromium.launch = () => launch(how).catch(() => launch(how));`;
  const env = { ...process.env, A11Y_ROOT: folder, GITHUB_STEP_SUMMARY: "", NODE_OPTIONS: `--import=data:text/javascript,${encodeURIComponent(start)}` };
  let text = "";
  const child = spawn("node", [join(dir, "a11y.mjs"), "--report", report], { cwd: APP, env });
  child.stdout.on("data", (d) => (text += d));
  child.stderr.on("data", (d) => (text += d));
  const ended = await new Promise((done) => child.on("close", done));
  try {
    return { ended, text, ...JSON.parse(readFileSync(report, "utf8")) };
  } catch {
    throw new Error(`no report: ${text.slice(-600)}`);
  }
}
export const [folder] = await Promise.all([built(), browser()]);
// Two buttons of 20 x 20 pixels side by side, on every page of a copy of the portal; only the first page of the settings is looked at.
export const small = mkdtempSync(join(tmpdir(), "small-"));
cpSync(folder, small, { recursive: true });
export const button = '<button style="position:fixed;top:300px;left:LEFTpx;width:20px;height:20px;padding:0;z-index:99999" aria-label="small">x</button>';
writeFileSync(join(small, "index.html"), readFileSync(join(small, "index.html"), "utf8").replace("</body>", `${button.replace("LEFT", "300")}${button.replace("LEFT", "320")}</body>`));
export const one = mkdtempSync(join(APP, "a11y", ".one-"));
cpSync(join(APP, "a11y/a11y.mjs"), join(one, "a11y.mjs"));
writeFileSync(join(one, "a11y.config.mjs"), 'import config from "../a11y.config.mjs";\nexport default { ...config, widths: [1280], pages: config.pages.slice(0, 1) };\n');
export const [all, bad] = await Promise.all([a11y(folder), a11y(small, one)].map((p) => p.catch((error) => ({ error })))).finally(() => (rmSync(one, { recursive: true }), rmSync(small, { recursive: true })));
export const taken = (run) => {
  if (run.error) throw run.error;
  return run;
};
