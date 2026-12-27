/*
Scenario check of PORT-015: the portal in the engines of Chrome, Firefox and Safari.

Written by the architect. This file is the whole issue: nothing else is written for it. Every page of ../pages.mjs is opened with its
data in each engine at 1024 pixels, the health page also at 360. A page is good when it shows its content, writes no error
and needs no sideways scrolling. Of a page that is not good a picture is stored in the folder "browsers" of the folder for
temporary files, or in BROWSER_PICTURES. When a page fails, the fault is in the code of that page: say which one and stop.
*/
import { existsSync, mkdirSync, statSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { Cases, portal } from "../browser.mjs";
import { FILES, PAGES, address, show } from "../pages.mjs";

const PROVES = ["portal/app/src/*"];

const ENGINES = ["chromium", "firefox", "webkit"];
const PICTURES = process.env.BROWSER_PICTURES ?? join(tmpdir(), "browsers");
/** What must stand on a page; one that is not written yet shows the page of an unknown address. */
const WORDS = { "/": /\d of \d+ sources need a look/, "/source/nbp_interest_rates": /NBP interest rates/, "/sql": /05_archive/, "/nothing-here": /There is no page/ };

/** Opens a page and says "good" or what is wrong; `spoil` runs in it before anything else. */
async function look(engine, page, width, spoil) {
  const name = `${engine} ${page.address}`;
  const picture = join(PICTURES, `${name.replace(/[^a-z0-9]+/gi, "-")}-${width}.png`);
  let screen;
  const wrong = [];
  try {
    screen = await portal({ engine, files: FILES, width, height: 800, visit: address(page, "full") });
    if (spoil) await screen.page.addInitScript(spoil);
    await show(screen.page);
    const words = WORDS[page.address] ?? /\S/;
    await screen.page.waitForFunction((w) => new RegExp(w).test(document.body.innerText), words.source, { timeout: 15_000 });
    const over = await screen.page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    if (over > 0) wrong.push(`${over} pixels are cut at ${width}`);
  } catch (error) {
    wrong.push(error.message.split("\n")[0]);
  }
  wrong.push(...(screen?.errors ?? []));
  if (!wrong.length) return "good";
  mkdirSync(PICTURES, { recursive: true });
  await screen?.page.screenshot({ path: picture }).catch(() => undefined);
  const stored = existsSync(picture) && statSync(picture).size > 1000 ? "picture stored" : "no picture";
  return { said: `failed: ${name}, ${stored}`, wrong };
}
/** The engines work side by side, each page after page. */
const all = async (engines, pages, width, spoil) =>
  (await Promise.all(engines.map(async (engine) => {
    const found = [];
    for (const page of pages) found.push(await look(engine, page, width, spoil?.(page)));
    return found;
  }))).flat();
const summary = (found, words) => [`${words} => ${found.filter((f) => f === "good").length} good`, ...found.filter((f) => f !== "good")];

const cases = new Cases();
await cases.same("S-PORT-015-1", "3 engines x 6 pages => 18 good", async () => summary(await all(ENGINES, PAGES, 1024), `${ENGINES.length} engines x ${PAGES.length} pages`), ["3 engines x 6 pages => 18 good"]);
await cases.same("S-PORT-015-2", "360 px => 3 good", async () => summary(await all(ENGINES, PAGES.slice(0, 1), 360), "360 px"), ["360 px => 3 good"]);
await cases.same("S-PORT-015-3", "Safari, /sql => failed: webkit /sql, picture stored", async () => {
  const two = PAGES.filter((p) => ["/", "/sql"].includes(p.address));
  const found = await all(["webkit"], two, 1024, (page) => (page.address === "/sql" ? 'setTimeout(() => { throw new Error("this engine cannot do it"); }, 0);' : undefined));
  return found.map((f) => f.said ?? f);
}, ["good", "failed: webkit /sql, picture stored"]);
await cases.end();
