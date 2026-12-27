/*
Scenario check of PORT-016: speed and availability are measured. The page that shows the numbers is PORT-025.

Written by the architect before the code. The parts:

  portal/app/src/health/measure.py    the names of .assembly/agreed/portal/app/src/health/measure.py. hourly() asks reachable() and
                              weekly() asks measure() once per entry of addresses(); both read and keep FILE through read() and
                              keep(content) of the same module, which use the client of ingestion/common/r2.py. reachable() never looks at
                              the state of the platform: a failed run changes nothing in what it opens. The module imports yaml and
                              ingestion.common.r2 only inside the functions that need them. A read() that fails ends the step; it never
                              starts again from an empty file. The folders app, src and health need no __init__.py.
  portal/steps.yaml           portal.readable: {run: "portal.app.src.health.measure:hourly", when: hourly}
                              portal.speed: {run: "portal.app.src.health.measure:weekly", when: weekly}
  src/health/speed.yaml       the address / with the files that the health page reads.
*/
import { spawnSync } from "node:child_process";
import { Cases, ROOT } from "../browser.mjs";

const PROVES = ["portal/app/src/health/measure.py", "portal/steps.yaml", "portal/app/src/health/speed.yaml"];

const python = (program) => {
  const text = `import json, sys\nfrom pathlib import Path\n${program}`;
  const names = ["python3.12", "python3"];
  const done = names.map((name) => () => spawnSync(name, ["-c", text], { cwd: ROOT, encoding: "utf8", env: { PATH: process.env.PATH, HOME: process.env.HOME, PYTHONPATH: ROOT } })).reduce((found, run) => (found && !found.error ? found : run()), undefined);
  if (done.status) throw new Error(done.stderr.trim().split("\n").at(-1));
  return JSON.parse(done.stdout.trim().split("\n").at(-1));
};
/** Two steps with a storage in memory and answers of our own. */
const steps = (program) => python(`
from portal.app.src.health import measure
kept = {"now": {"made": "", "months": [{"month": "2026-12", "checks": 743, "failed": 3}], "speed": [{"address": "/", "seconds": 1.1, "measured": "2026-12-20"}, {"address": "/x", "seconds": 1.2, "measured": "2026-12-20"}]}}
measure.read = lambda: json.loads(json.dumps(kept["now"]))
measure.keep = lambda content: kept.update(now=content)
${program}`);

const cases = new Cases();
await cases.same("S-PORT-016-1", "743 checks, then a good and a failed one => 745 checks, 4 failed", () => steps(`
measure.reachable = lambda: True
measure.hourly()
measure.reachable = lambda: False
measure.hourly()
months = kept["now"]["months"]
print(json.dumps([f'{sum(m["checks"] for m in months)} checks, {sum(m["failed"] for m in months)} failed', len(kept["now"]["speed"])]))`), ["745 checks, 4 failed", 2]);
await cases.same("S-PORT-016-1", "each check is counted in its month", () => python(`
from portal.app.src.health.measure import counted
one = counted({}, True, "2026-12-31T22:00:00Z")
two = counted(one, False, "2026-12-31T23:00:00Z")
three = counted(two, False, "2027-01-01T00:00:00Z")
print(json.dumps([one["months"], three["months"], three["made"]]))`), [[{ month: "2026-12", checks: 1, failed: 0 }], [{ month: "2026-12", checks: 2, failed: 1 }, { month: "2027-01", checks: 1, failed: 1 }], "2027-01-01T00:00:00Z"]);
await cases.same("S-PORT-016-1", "the steps have their time", () => python(`
import yaml
print(json.dumps(yaml.safe_load(Path("portal/steps.yaml").read_text())))`), { "portal.readable": { run: "portal.app.src.health.measure:hourly", when: "hourly" }, "portal.speed": { run: "portal.app.src.health.measure:weekly", when: "weekly" } });

await cases.same("S-PORT-016-2", "94 times 1.0 s and 6 times 1.7 s => 1.7 s for the week; an address that breaks keeps its old time", () => steps(`
def measured(entry):
    if entry["address"] == "/x":
        raise RuntimeError("does not open")
    return [1.0] * 94 + [1.7] * 6
measure.addresses = lambda root=None: [{"address": "/x", "files": []}, {"address": "/", "files": []}, {"address": "/new", "files": []}]
measure.measure = measured
measure.weekly()
print(json.dumps([sorted([e["address"], f'{e["seconds"]} s'] for e in kept["now"]["speed"]), kept["now"]["months"][0]["checks"]]))`), [[["/", "1.7 s"], ["/new", "1.7 s"], ["/x", "1.2 s"]], 743]);
await cases.same("S-PORT-016-2", "the 95th of 100 and of 10 times, in any order", () => python(`
from portal.app.src.health.measure import slowest_but_five
hundred = [i / 10 for i in range(100, 0, -1)]
print(json.dumps([slowest_but_five(hundred), slowest_but_five([3.0, 1.0, 2.0]), hundred[0]]))`), [9.5, 3, 10]);
await cases.same("S-PORT-016-2", "every speed.yaml is found, the health page with the files it reads", () => python(`
import tempfile
from portal.app.src.health.measure import addresses
root = Path(tempfile.mkdtemp())
for place, text in (("b/list", "- address: /b\\n  files: [one.json]\\n- address: /c\\n  files: []\\n"), ("a", "- address: /a\\n  files: [two.json]\\n")):
    (root / "portal/app/src" / place).mkdir(parents=True)
    (root / "portal/app/src" / place / "speed.yaml").write_text(text)
own = [e for e in addresses() if e["address"] == "/"]
print(json.dumps([addresses(root), len(own), "_control/health.json" in own[0]["files"]]))`), [[{ address: "/a", files: ["two.json"] }, { address: "/b", files: ["one.json"] }, { address: "/c", files: [] }], 1, true]);

await cases.same("S-PORT-016-3", "HTTP 503 => step failed, numbers kept", () => steps(`
def broken():
    raise RuntimeError("503")
before = json.dumps(kept["now"])
measure.read = broken
measure.reachable = lambda: True
try:
    ended = measure.hourly()
except Exception:
    ended = 1
print(json.dumps(f'step {"failed" if ended else "good"}, numbers {"kept" if json.dumps(kept["now"]) == before else "lost"}'))`), "step failed, numbers kept");

await cases.end();
