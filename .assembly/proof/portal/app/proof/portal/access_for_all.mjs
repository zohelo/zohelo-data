/*
Scenario check of PORT-014: the portal can be used by everyone.

Written by the architect before the code. The accessibility check a11y/a11y.mjs, which runs with every pull request, stays as it is and
gets other settings:

  a11y/a11y.config.mjs       takes PAGES, STATES, address and show from ../proof/pages.mjs, which stands there already.
        pages                every page in every state, 24 in all: { name: "Health, full", path: address(page, state) }, in the order of
                             PAGES and STATES, at 1280 pixels. The health page is also looked at at 390 pixels: its widths are
                             [1280, 390], those of the others [1280].
        widths               [1280, 390]
        prepare              show, which gives the page the answers of its state
        ready                "main", which Frame.tsx puts around every page
        root, spa, api, ignoreResponses      as they are
  a11y/a11y-baseline.json    {}      no old exceptions are left
  src/components/explorer/LakehouseExplorer.tsx    the small button before a table that opens its files has no name: aria-label "Files of
                             <table>" and aria-expanded. Nothing else changes there.

  When another page breaks a rule, that is the fault of its own code: say so and name the page, the rule and the element. Neither an
  exception nor a left out page is a repair.
*/

import { Cases, portal } from "../browser.mjs";
import { FILES, NOW, PAGES, STATES, address } from "../pages.mjs";
import { all, bad, taken } from '../worlds/portal_access_for_all.mjs';

const PROVES = ["portal/app/a11y/a11y.config.mjs", "portal/app/src/components/explorer/LakehouseExplorer.tsx", "portal/app/a11y/a11y-baseline.json"];

const cases = new Cases();

await cases.same("S-PORT-014-1", "6 pages x 4 states => 0 violations", () => {
  const { errors, violations, pages, ended } = taken(all);
  const names = new Set(pages.map((p) => p.name));
  const states = STATES.filter((s) => PAGES.every((p) => names.has(`${p.name}, ${s}`)));
  const faults = violations.map((v) => `${v.page} at ${v.width}: ${v.rule} ${v.targets.slice(0, 2)}`);
  return [`${names.size / states.length} pages x ${states.length} states => ${violations.length} violations`, ...faults, ...errors.map((e) => `${e.page}: ${e.problem}`), ended];
}, ["6 pages x 4 states => 0 violations", 0]);
await cases.same("S-PORT-014-1", "each page at its address, the health page also on a phone", () => {
  const { pages, widths } = taken(all);
  return [pages.map((p) => p.path), widths, pages.filter((p) => !p.widths || p.widths.includes(390)).map((p) => p.name)];
}, [PAGES.flatMap((p) => STATES.map((s) => address(p, s))), [1280, 390], STATES.map((s) => `Health, ${s}`)]);

await cases.same("S-PORT-014-2", "health page => all buttons reached", async () => {
  const { page } = await portal({ files: FILES, now: NOW });
  await page.getByRole("heading", { level: 1, name: /need a look/ }).waitFor();
  await page.waitForLoadState("networkidle");
  const missed = await page.evaluate(() => {
    const seen = (e) => e.getClientRects().length && getComputedStyle(e).visibility !== "hidden";
    const all = [...document.querySelectorAll("a[href], button:not(:disabled), input:not(:disabled), select, textarea, summary")].filter((e) => seen(e) && e.tabIndex >= 0);
    all.forEach((e, i) => (e.dataset.nr = i));
    window.look = (e) => ["outlineStyle", "outlineWidth", "outlineColor", "boxShadow", "backgroundColor", "borderColor"].map((k) => getComputedStyle(e)[k]).join("|");
    window.before = all.map(window.look);
    window.left = new Set(all.map((e) => e.dataset.nr));
    document.activeElement?.blur();
    return all.length;
  });
  const unseen = [];
  for (let i = 0; i < missed + 10; i++) {
    await page.keyboard.press("Tab");
    const pale = await page.evaluate(() => {
      const e = document.activeElement;
      if (!e?.dataset?.nr) return "";
      window.left.delete(e.dataset.nr);
      return window.look(e) === window.before[Number(e.dataset.nr)] ? e.outerHTML.slice(0, 80) : "";
    });
    if (pale) unseen.push(pale);
  }
  const left = await page.evaluate(() => [...window.left].map((nr) => document.querySelector(`[data-nr="${nr}"]`)?.outerHTML.slice(0, 80)));
  return [missed > 5, left.length ? left : "all buttons reached", unseen];
}, [true, "all buttons reached", []]);
await cases.same("S-PORT-014-2", "Enter opens what has the focus", async () => {
  const { page } = await portal({ files: FILES, now: NOW });
  const link = page.getByRole("region", { name: "Broken or late" }).getByRole("link", { name: "gus_bdl", exact: true });
  await link.waitFor();
  for (let i = 0; i < 60 && !(await link.evaluate((e) => e === document.activeElement)); i++) await page.keyboard.press("Tab");
  await page.keyboard.press("Enter");
  await page.waitForURL("**/source/gus_bdl");
  return new URL(page.url()).pathname;
}, "/source/gus_bdl");

await cases.same("S-PORT-014-1", "20 px => refused: at least 24", () => {
  const { ended, violations, pages, errors } = taken(bad);
  const found = violations.find((v) => v.rule === "target-size");
  return [pages[0].name, errors, ended === 1 && found ? `refused: at least ${/(\d+)px/.exec(found.help)?.[1]}` : `accepted, ${violations.map((v) => v.rule)}`];
}, ["Health, full", [], "refused: at least 24"]);
await cases.end();
