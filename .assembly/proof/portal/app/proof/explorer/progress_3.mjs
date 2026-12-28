/*
Scenario check of EXPL-058: waiting that can be seen and stopped.

Written by the architect before the code. The parts:

  src/explorer/values/read.ts       loads every data file whole, up to 6 at a time, and gives them to the engine afterwards. onProgress(share) is called whenever a file has arrived: files that are there / all files,
                                    1 at the end. signal ends all requests that still run, and the promise breaks at once with a DOMException called "AbortError"; what arrives later is thrown away. A line that
                                    is lost breaks it with an Error.
  src/explorer/values/Progress.tsx  export default function Progress({ share, onStop }): <Waiting> of src/shell with what="Loading the values", the share as progress and onStop; so nothing for 1 second, and from 10 seconds
                                    on "40 percent" and the button "Stop". Several measures: the mean of their shares.
  src/explorer/table/page.tsx       shows <Progress> while it loads; the old table stays below it. "Stop" ends the load: "Stopped. Nothing was changed."; the choice stays as it was made, the table is the old one (none after the
                                    first load), and "Show" loads again. A load that breaks off: <Message what="The values could not be loaded." onRetry>, the choice and the old table stay.
*/
import { Cases } from "../browser.mjs";
import { grid, soon } from "../explorer.mjs";
import { loading } from '../worlds/explorer_progress.mjs';

const PROVES = ["portal/app/src/explorer/table/page.tsx", "portal/app/src/explorer/values/Progress.tsx", "portal/app/src/explorer/values/read.ts"];

const cases = new Cases();

await cases.same("S-EXPL-058-3", 'line lost => sentence and "Try again"', async () => {
  const screen = await loading({ failed: ["births"] });
  const said = await screen.says("The values could not be loaded.");
  const [rows, chosen] = [(await grid(screen)).rows.length, await screen.chosen()];
  screen.next({});
  await screen.page.getByRole("button", { name: "Try again" }).click();
  return [said, rows, chosen, await soon(async () => (await grid(screen)).rows.length, 16)];
}, [true, 17, true, 16]);
await cases.end();
