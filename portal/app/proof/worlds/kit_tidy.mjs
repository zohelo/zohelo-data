/*
What the checks of KITS-003 and its other parts build: the given data and how a page is read.

Written by the architect before the code; it holds no case itself.
*/

import { mount, once } from "../browser.mjs";
import { made, openKit } from "../kit.mjs";
export const NAMES = ["Unemployment rate", "Average wage", "Live births"];
export const HOLE = { missing: ["wages TERC:04 2020"], secret: ["births TERC:06 2021"] };

/** From the first click to the file: the time of the machine, and 15 seconds of a person for every step. */
export const run = once(async () => {
  const state = made(HOLE);
  const begin = Date.now();
  const kit = await openKit(state);
  await kit.choose(NAMES, "voivodeship", 2016, 2025);
  const shown = await kit.says("3 of 160 rows");
  const file = await kit.save();
  return { kit, file, shown, machine: (Date.now() - begin) / 1000 };
});

/** The functions of tidy.ts, called in the browser. */
export const parts = once(async () => {
  const screen = await mount({ entry: `import * as tidy from "@/kit/tidy"; Object.assign(window, { tidy });` });
  await screen.page.waitForFunction(() => window.tidy);
  return (name, ...given) => screen.page.evaluate(([n, g]) => window.tidy[n](...g), [name, given]);
});
export const file = async () => (await run()).file;
