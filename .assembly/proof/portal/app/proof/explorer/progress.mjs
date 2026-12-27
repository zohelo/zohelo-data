/*
Scenario check of EXPL-016: waiting that can be seen and stopped.

Written by the architect before the code. The parts:

  src/explorer/values/read.ts       loads every data file whole, up to 6 at a time, and gives them to the engine afterwards. onProgress(share) is called whenever a file has arrived: files that are there / all files,
                                    1 at the end. signal ends all requests that still run, and the promise breaks at once with a DOMException called "AbortError"; what arrives later is thrown away. A line that
                                    is lost breaks it with an Error.
  src/explorer/values/Progress.tsx  export default function Progress({ share, onStop }): <Waiting> of src/shell with what="Loading the values", the share as progress and onStop; so nothing for 1 second, and from 10 seconds
                                    on "40 percent" and the button "Stop". Several measures: the mean of their shares.
  src/explorer/table/page.tsx       shows <Progress> while it loads; the old table stays below it. "Stop" ends the load: "Stopped. Nothing was changed."; the choice stays as it was made, the table is the old one (none after the
                                    first load), and "Show" loads again. A load that breaks off: <Message what="The values could not be loaded." onRetry>, the choice and the old table stay.
*/
import { barriers, Cases, once, plain, portal } from "../browser.mjs";
import { block, explorer, grid, lake, loads, soon } from "../explorer.mjs";

const PROVES = ["portal/app/src/explorer/values/Progress.tsx", "portal/app/src/explorer/values/read.ts", "portal/app/src/explorer/table/page.tsx"];

const cases = new Cases();
const first = once(() => explorer("table/page", { visit: "/explorer/m/births" }));
/** The first table is there; the next load does what `next` says. */
const loading = async (next) => {
  let special = {};
  const screen = await (await first()).again({ special: () => special, now: "2026-12-27T14:47:00+01:00" });
  await grid(screen);
  special = next;
  const part = screen.page.getByRole("region", { name: "What to show" });
  const areas = part.getByRole("group", { name: "Areas", exact: true });
  if (await part.getByRole("button", { name: /^Areas: / }).count()) {
    await part.getByRole("button", { name: /^Areas: / }).click();
    await areas.getByRole("checkbox", { name: "Poland" }).uncheck();
    await part.getByRole("button", { name: "Show", exact: true }).click();
  } else await screen.page.reload();
  await soon(async () => (await loads(screen)).length > 0 && (await screen.page.evaluate(() => typeof window.share)), "function");
  return { ...screen, next: (now) => (special = now), chosen: async () => plain(await part.innerText()).includes("16 chosen") };
};
const seen = async (screen, words) => (await screen.text()).includes(words);

await cases.same("S-EXPL-016-1", '8 of 20 files => "40 percent"', async () => {
  const screen = await loading({ held: true });
  await soon(() => screen.page.evaluate(() => typeof window.go), "function");
  await screen.page.evaluate(() => window.share(0.4));
  await screen.clock.runFor(5000);
  const early = await seen(screen, "40 percent");
  await screen.clock.runFor(6000);
  return [early, await soon(() => seen(screen, "40 percent"), true), await screen.page.getByRole("button", { name: "Stop", exact: true }).count()];
}, [false, true, 1]);
await cases.same("S-EXPL-016-1", "read.ts counts the files that have arrived; a stop and a lost line end it", async () => {
  const files = Array.from({ length: 20 }, (_, n) => ({ key: `04_gold/part${String(n).padStart(2, "0")}.parquet`, bytes: 1000 }));
  let given = 0;
  let lost = false;
  const more = `
import { readValues } from "@/explorer/values/read";
Object.assign(window, { start: () => {
  const control = new AbortController();
  const state = { shares: [], end: "" };
  readValues({ measure: "births", areas: ["PL"], periods: ["2025"] }, { signal: control.signal, onProgress: (share) => state.shares.push(share) }).then(() => (state.end = "values"), (error) => (state.end = error.name));
  Object.assign(window, { state, control });
} });`;
  const screen = await portal({
    more,
    visit: "/nothing-here",
    files: { "06_published/portal/v1/blocks/births.json": block("births", { files }) },
    answers: (path) => {
      if (!path.startsWith("/api/explorer/links?file=")) return undefined;
      if (lost) return new Response("", { status: 503 });
      return given++ < 8 ? new Response("not read before all are there") : new Promise(() => undefined);
    },
  });
  await screen.page.waitForFunction(() => window.start);
  await screen.page.evaluate(() => window.start());
  const share = await soon(() => screen.page.evaluate(() => window.state.shares.at(-1)), 0.4);
  await screen.page.evaluate(() => window.control.abort());
  const stopped = await soon(() => screen.page.evaluate(() => window.state.end), "AbortError");
  lost = true;
  await screen.page.evaluate(() => window.start());
  return [share, stopped, await soon(() => screen.page.evaluate(() => window.state.end), "Error")];
}, [0.4, "AbortError", "Error"]);

await cases.same("S-EXPL-016-2", 'stop at 40 percent => "Stopped. Nothing was changed."', async () => {
  const screen = await loading({ held: true });
  await soon(() => screen.page.evaluate(() => typeof window.go), "function");
  await screen.page.evaluate(() => window.share(0.4));
  await screen.clock.runFor(11_000);
  await screen.page.getByRole("button", { name: "Stop", exact: true }).click();
  const said = await screen.says("Stopped. Nothing was changed.");
  const [rows, chosen] = [(await grid(screen)).rows.length, await screen.chosen()];
  screen.next({});
  await screen.page.getByRole("button", { name: "Show", exact: true }).click();
  return [said, rows, chosen, await soon(async () => (await grid(screen)).rows.length, 16)];
}, [true, 17, true, 16]);
await cases.same("S-EXPL-016-3", 'line lost => sentence and "Try again"', async () => {
  const screen = await loading({ failed: ["births"] });
  const said = await screen.says("The values could not be loaded.");
  const [rows, chosen] = [(await grid(screen)).rows.length, await screen.chosen()];
  screen.next({});
  await screen.page.getByRole("button", { name: "Try again" }).click();
  return [said, rows, chosen, await soon(async () => (await grid(screen)).rows.length, 16)];
}, [true, 17, true, 16]);
await cases.same("S-EXPL-016-1", "everyone can use it: no barrier that a script finds", async () => {
  const screen = await loading({ held: true });
  await screen.clock.runFor(11_000);
  return barriers(screen);
}, []);
await cases.end();
