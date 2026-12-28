/*
Scenario check of PORT-047: the portal can be used by everyone.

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

import { readFileSync } from "node:fs";

import { join } from "node:path";
import { APP, Cases, plain } from "../browser.mjs";

const PROVES = ["portal/app/a11y/a11y-baseline.json", "portal/app/a11y/a11y.config.mjs", "portal/app/src/components/explorer/LakehouseExplorer.tsx"];

const cases = new Cases();

await cases.same("S-PORT-047-3", "a11y-baseline.json => {}", () => plain(readFileSync(join(APP, "a11y/a11y-baseline.json"), "utf8")), "{}");
await cases.end();
