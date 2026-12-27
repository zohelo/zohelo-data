/*
Scenario check of PORT-025: the health page shows speed and availability. PORT-016 measures them.

Written by the architect before the code. The parts:

  functions/api/speed.js      onRequestGet({ env }): the content of _control/speed.json; not there: 404, cannot be read: 503. Its form stands in
                              .assembly/agreed/portal/app/src/health/measure.py.
  src/health/page.tsx         one more part, <section aria-label="Speed and availability">:
                                Portal and files readable in December: 99.6 percent, goal 99.5        the newest month
                                / opens in 1.7 s, goal 2 s                                            one line per address
                              Not measured yet: no file, or a file without numbers.   Could not be read: 503.
*/
import { ask, BROKEN, Cases, mount, once, plain } from "../browser.mjs";

const PROVES = ["portal/app/src/health/page.tsx", "portal/app/functions/api/speed.js"];

const health = { "_control/health.json": { made: "2026-12-27T13:20:00Z", sources: [{ source: "nbp", step: "", state: "failed", since: "2026-12-27T01:10:00Z", next_run: "", reason: "build failed" }] }, "06_published/v1/status.json": { version: 1 } };
const speed = (months, seconds = 1.7) => ({ ...health, "_control/speed.json": { made: "2026-12-27T13:00:00Z", months, speed: seconds ? [{ address: "/", seconds, measured: "2026-12-27" }] : [] } });
const december = [{ month: "2026-11", checks: 720, failed: 0 }, { month: "2026-12", checks: 744, failed: 3 }];

const cases = new Cases();
const first = once(() => mount({ page: "src/health/page.tsx", now: "2026-12-27T14:47:00+01:00", files: speed(december) }));
const part = async (files) => {
  const screen = await (await first()).again({ files });
  const place = screen.page.getByRole("region", { name: "Speed and availability" });
  await place.getByText(/readable|measured|read/).first().waitFor();
  return plain(await place.innerText());
};
const line = (text, start) => (text.includes(start) ? text.slice(text.indexOf(start), text.indexOf(start) + start.length + 24) : text);

await cases.same("S-PORT-025-1", '741 of 744 => "99.6 percent, goal 99.5"', async () => (await part(speed(december))).includes("readable in December: 99.6 percent, goal 99.5"), true);
await cases.same("S-PORT-025-1", "a month without a fault, before the speed was measured", async () => (await part(speed([{ month: "2026-12", checks: 10, failed: 0 }], 0))).includes("December: 100.0 percent, goal 99.5"), true);
await cases.same("S-PORT-025-1", "no number yet, and a file that cannot be read", async () => [(await part(health)).includes("Not measured yet"), (await part(speed([], 0))).includes("Not measured yet"), (await part({ ...health, "_control/speed.json": BROKEN })).includes("Could not be read")], [true, true, true]);

await cases.same("S-PORT-025-2", '95th: 1.7 s => "1.7 s, goal 2 s"', async () => line(await part(speed(december)), "/ opens in "), "/ opens in 1.7 s, goal 2 s");

await cases.same("S-PORT-025-3", "build failed => files answer 200", async () => {
  const answers = [];
  for (const path of ["/api/speed", "/api/health", "/api/published/v1/status.json"]) answers.push((await ask(path, { files: speed(december) })).status);
  return `files answer ${[...new Set(answers)].join(" and ")}`;
}, "files answer 200");
await cases.same("S-PORT-025-3", "the page of the failed build shows the numbers", async () => {
  const screen = await first();
  return [await screen.says("1 of 1 sources need a look"), await screen.says("99.6 percent")];
}, [true, true]);

await cases.end();
