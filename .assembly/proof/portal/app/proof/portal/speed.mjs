/*
Scenario check of PORT-016: speed and availability.

Written by the architect before the code. The parts:

  portal/measure.py           the names of .assembly/agreed/portal/measure.py. hourly() asks reachable() and weekly() asks
                              measure() once per entry of addresses(); both read and keep FILE through read() and keep(content) of
                              the same module, which use the client of ingestion/common/r2.py. reachable() never looks at the state
                              of the platform: a failed run changes nothing in what it opens. The module imports yaml and
                              ingestion.common.r2 only inside the functions that need them. A read() that fails ends the step; it never starts again from an empty file.
  portal/steps.yaml           portal.readable: {run: "portal.measure:hourly", when: hourly}
                              portal.speed: {run: "portal.measure:weekly", when: weekly}
  src/health/speed.yaml       the address / with the files that the health page reads.
  functions/api/speed.js      onRequestGet({ env }): the content of _control/speed.json; not there: 404, cannot be read: 503.
  src/health/page.tsx         one more part, <section aria-label="Speed and availability">:
                                Portal and files readable in December: 99.6 percent, goal 99.5        the newest month
                                / opens in 1.7 s, goal 2 s                                            one line per address
                              Not measured yet: no file, or a file without numbers.   Could not be read: 503.
*/
import { spawnSync } from "node:child_process";
import { ask, BROKEN, Cases, mount, once, plain, ROOT } from "../browser.mjs";

const PROVES = ["portal/measure.py", "portal/steps.yaml", "portal/app/src/health/speed.yaml", "portal/app/functions/api/speed.js", "portal/app/src/health/page.tsx"];

const python = (program) => {
  const text = `import json, sys\nfrom pathlib import Path\n${program}`;
  const names = ["python3.12", "python3"];
  const done = names.map((name) => () => spawnSync(name, ["-c", text], { cwd: ROOT, encoding: "utf8", env: { PATH: process.env.PATH, HOME: process.env.HOME, PYTHONPATH: ROOT } })).reduce((found, run) => (found && !found.error ? found : run()), undefined);
  if (done.status) throw new Error(done.stderr.trim().split("\n").at(-1));
  return JSON.parse(done.stdout.trim().split("\n").at(-1));
};
/** Two steps with a storage in memory and answers of our own. */
const steps = (program) => python(`
from portal import measure
kept = {"now": {"made": "", "months": [{"month": "2026-12", "checks": 743, "failed": 3}], "speed": [{"address": "/", "seconds": 1.1, "measured": "2026-12-20"}, {"address": "/x", "seconds": 1.2, "measured": "2026-12-20"}]}}
measure.read = lambda: json.loads(json.dumps(kept["now"]))
measure.keep = lambda content: kept.update(now=content)
${program}`);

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

await cases.same("S-PORT-016-1", '741 of 744 => "99.6 percent, goal 99.5"', async () => (await part(speed(december))).includes("readable in December: 99.6 percent, goal 99.5"), true);
await cases.same("S-PORT-016-1", "a month without a fault, before the speed was measured", async () => (await part(speed([{ month: "2026-12", checks: 10, failed: 0 }], 0))).includes("December: 100.0 percent, goal 99.5"), true);
await cases.same("S-PORT-016-1", "no number yet, and a file that cannot be read", async () => [(await part(health)).includes("Not measured yet"), (await part(speed([], 0))).includes("Not measured yet"), (await part({ ...health, "_control/speed.json": BROKEN })).includes("Could not be read")], [true, true, true]);
await cases.same("S-PORT-016-1", "each check is counted in its month", () => python(`
from portal.measure import counted
one = counted({}, True, "2026-12-31T22:00:00Z")
two = counted(one, False, "2026-12-31T23:00:00Z")
three = counted(two, False, "2027-01-01T00:00:00Z")
print(json.dumps([one["months"], three["months"], three["made"]]))`), [[{ month: "2026-12", checks: 1, failed: 0 }], [{ month: "2026-12", checks: 2, failed: 1 }, { month: "2027-01", checks: 1, failed: 1 }], "2027-01-01T00:00:00Z"]);
await cases.same("S-PORT-016-1", "every hour one check more, a failed one too, and the speed stays", () => steps(`
measure.reachable = lambda: True
measure.hourly()
measure.reachable = lambda: False
measure.hourly()
months = kept["now"]["months"]
print(json.dumps([sum(m["checks"] for m in months), sum(m["failed"] for m in months), len(kept["now"]["speed"])]))`), [745, 4, 2]);
await cases.same("S-PORT-016-1", "the steps have their time", () => python(`
import yaml
print(json.dumps(yaml.safe_load(Path("portal/steps.yaml").read_text())))`), { "portal.readable": { run: "portal.measure:hourly", when: "hourly" }, "portal.speed": { run: "portal.measure:weekly", when: "weekly" } });

await cases.same("S-PORT-016-2", '95th: 1.7 s => "1.7 s, goal 2 s"', async () => line(await part(speed(december)), "/ opens in "), "/ opens in 1.7 s, goal 2 s");
await cases.same("S-PORT-016-2", "the 95th of 100 and of 10 times, in any order", () => python(`
from portal.measure import slowest_but_five
hundred = [i / 10 for i in range(100, 0, -1)]
print(json.dumps([slowest_but_five(hundred), slowest_but_five([3.0, 1.0, 2.0]), hundred[0]]))`), [9.5, 3, 10]);
await cases.same("S-PORT-016-2", "every speed.yaml is found, the health page with the files it reads", () => python(`
import tempfile
from portal.measure import addresses
root = Path(tempfile.mkdtemp())
for place, text in (("b/list", "- address: /b\\n  files: [one.json]\\n- address: /c\\n  files: []\\n"), ("a", "- address: /a\\n  files: [two.json]\\n")):
    (root / "portal/app/src" / place).mkdir(parents=True)
    (root / "portal/app/src" / place / "speed.yaml").write_text(text)
own = [e for e in addresses() if e["address"] == "/"]
print(json.dumps([addresses(root), len(own), "_control/health.json" in own[0]["files"]]))`), [[{ address: "/a", files: ["two.json"] }, { address: "/b", files: ["one.json"] }, { address: "/c", files: [] }], 1, true]);
await cases.same("S-PORT-016-2", "the week's time of each address; one that breaks keeps its old one", () => steps(`
def measured(entry):
    if entry["address"] == "/x":
        raise RuntimeError("does not open")
    return [1.0] * 94 + [1.7] * 6
measure.addresses = lambda root=None: [{"address": "/x", "files": []}, {"address": "/", "files": []}, {"address": "/new", "files": []}]
measure.measure = measured
measure.weekly()
print(json.dumps([sorted([e["address"], e["seconds"]] for e in kept["now"]["speed"]), kept["now"]["months"][0]["checks"]]))`), [[["/", 1.7], ["/new", 1.7], ["/x", 1.2]], 743]);

await cases.same("S-PORT-016-3", "build failed => files answer 200", async () => {
  const answers = [];
  for (const path of ["/api/speed", "/api/health", "/api/published/v1/status.json"]) answers.push((await ask(path, { files: speed(december) })).status);
  return `files answer ${[...new Set(answers)].join(" and ")}`;
}, "files answer 200");
await cases.same("S-PORT-016-3", "the page of the failed build shows the numbers", async () => {
  const screen = await first();
  return [await screen.says("1 of 1 sources need a look"), await screen.says("99.6 percent")];
}, [true, true]);
await cases.same("S-PORT-016-3", "a storage that cannot be read ends the step and nothing is overwritten", () => steps(`
def broken():
    raise RuntimeError("503")
before = json.dumps(kept["now"])
measure.read = broken
measure.reachable = lambda: True
try:
    ended = measure.hourly()
except Exception:
    ended = 1
print(json.dumps([bool(ended), json.dumps(kept["now"]) == before]))`), [true, true]);

await cases.end();
