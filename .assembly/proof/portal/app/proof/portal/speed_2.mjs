/*
Scenario check of PORT-048: speed and availability are measured. The page that shows the numbers is PORT-025.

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

await cases.same("S-PORT-048-3", "HTTP 503 => step failed, numbers kept", () => steps(`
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
