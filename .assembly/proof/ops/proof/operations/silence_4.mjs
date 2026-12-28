/*
Scenario check of OPER-060: one alert when nothing runs, and one when the clock itself is silent.

Written by the architect before the code. It starts the clock as Cloudflare does: scheduled(controller, env) of
ops/scheduler_worker/src/index.js, which imports ops/scheduler_parts/silence.js. Settled here for the coder:

- First the clock starts the scheduler, as today; then it looks. A fault of the look never stops the start; it is
  thrown afterwards, so that Cloudflare shows the event as failed.
- The time is controller.scheduledTime. It reads _control/health.json and _control/runs.json
  (.assembly/agreed/ops/runs/health.py) through env.LAKEHOUSE, a binding of R2: get(key) gives null or an object with
  text() and json(). The token asks for "issues: write" as well.
- "Nothing has run since 2026-12-26 10:00": `made` is older than 24 hours, or else `newest_record` is; the time is the
  one that is too old. "eurostat has not started since Mon 03:10": the newest line of the source in runs.json says
  "not started". While nothing runs at all, no single source is named. Times are UTC.
- An alert is an issue with the label "alert" and that text as its title. An open one whose title begins with the same
  words before "since" is not opened again; one of the clock is closed when its cause is gone. No other issue changes.
- wrangler.toml binds LAKEHOUSE with the bucket_name "set-by-deploy"; `scheduler_trigger.py deploy` gives wrangler a
  copy of the folder that holds the name from STORAGE_LAKEHOUSE_BUCKET_NAME.
- `scheduler_trigger.py heartbeat` counts every start of the clock, also when GitHub has more than 1,000 runs in the
  24 hours (it lists no more than 1,000 for one question). With 0 the annotation says "the clock is silent" and the
  end is 1, for which ops.yml opens the alert, as today.
*/

import { FRESH, LATE, NOTHING, OTHERS, alerts, closed, line, told } from '../worlds/operations_silence.mjs';

const PROVES = ["ops/scheduler_worker/src/index.js", "ops/scheduler_parts/silence.js", "ops/scheduler_worker/*", "ops/scheduler_trigger.py"];

const cases = [
  [`S-OPER-060-3 eurostat due Mon 03:10, now Tue 03:20`, (await alerts(FRESH, [...OTHERS, LATE], ['2026-12-29T03:20'])).titles.map((t) => `alert: ${t}`).join(' | '), 'alert: eurostat has not started since Mon 03:10'],
  [`S-OPER-060-3 it has started since`, await told(FRESH, [...OTHERS, line('eurostat', '2026-12-28T20:00Z'), LATE], ['2026-12-29T03:20']), '0 new alerts'],
  [`S-OPER-060-3 two sources, looked at twice`, await told(FRESH, [LATE, line('nbp', '2026-12-28T01:00Z', 'not started')], ['2026-12-29T03:20', '2026-12-29T03:50']), '2 new alerts | eurostat has not started since Mon 03:10 | nbp has not started since Mon 01:00'],
  [`S-OPER-060-3 good again, others stay`, await closed([NOTHING, 'eurostat has not started since Mon 03:10', 'nbp has not started since Mon 01:00', 'gus failed'], FRESH, [...OTHERS, LATE]), 'eurostat has not started since Mon 03:10 | gus failed'],
];

let failed = 0;
for (const [name, found, expected] of cases) {
  const right = found === expected;
  if (!right) failed += 1;
  console.log(`${right ? 'ok' : 'FAILED'} ${name}`);
  if (!right) console.log(`  expected ${expected}, found ${found}`);
}
console.log(`${cases.length} cases, ${failed} failed`);
process.exitCode = failed ? 1 : 0;
