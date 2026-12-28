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
import { Cases, portal } from "../browser.mjs";
import { block, soon } from "../explorer.mjs";

const cases = new Cases();

await cases.same("S-EXPL-016-1", "read.ts counts the files that have arrived; a stop and a lost line end it", async () => {
  const files = Array.from({ length: 20 }, (_, n) => ({ key: `04_gold/part${String(n).padStart(2, "0")}.parquet`, bytes: 1000 }));
  let given = 0;
  let lost = false;
  const more = `
import { readValues } from "@/explorer/values/read";

const PROVES = ["portal/app/src/explorer/values/read.ts", "portal/app/src/explorer/values/Progress.tsx", "portal/app/src/explorer/table/page.tsx"];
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

await cases.end();
