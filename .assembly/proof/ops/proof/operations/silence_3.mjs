/*
Scenario check of OPER-059: one alert when nothing runs, and one when the clock itself is silent.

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

import { FRESH, LATE, NOTHING, OTHERS, SILENT, told } from '../worlds/operations_silence.mjs';

const PROVES = ["ops/scheduler_worker/src/index.js", "ops/scheduler_parts/silence.js", "ops/scheduler_worker/*", "ops/scheduler_trigger.py"];

const cases = [
  [`S-OPER-059-1 made 2026-12-26 10:00, now 2026-12-27 11:00`, await told(SILENT, OTHERS, ['2026-12-27T11:00']), `1 new alert | ${NOTHING}`],
  [`S-OPER-059-1 made less than 24 hours ago`, await told(SILENT, OTHERS, ['2026-12-27T09:49']), '0 new alerts'],
  [`S-OPER-059-1 made now, but no record is newer`, await told({ ...FRESH, newest_record: '2026-12-28T02:00Z' }, [], ['2026-12-29T03:20']), '1 new alert | Nothing has run since 2026-12-28 02:00'],
  [`S-OPER-059-1 everything runs`, await told(FRESH, OTHERS, ['2026-12-29T03:20']), '0 new alerts'],
  [`S-OPER-059-1 nothing runs, a source is late too`, await told(SILENT, [LATE], ['2026-12-29T03:20']), `1 new alert | ${NOTHING}`],
  [`S-OPER-059-2 alert already open`, await told(SILENT, OTHERS, ['2026-12-27T12:00'], [NOTHING]), '0 new alerts'],
  [`S-OPER-059-2 one hour later`, await told(SILENT, OTHERS, ['2026-12-27T11:00', '2026-12-27T12:00', '2026-12-27T13:00']), `1 new alert | ${NOTHING}`],
  [`S-OPER-059-2 among 120 other alerts`, await told(SILENT, OTHERS, ['2026-12-27T12:00'], [NOTHING, ...Array(120).fill('nbp failed')]), '0 new alerts'],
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
