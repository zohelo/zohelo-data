/*
Scenario check of OPER-008: one alert when nothing runs, and one when the clock itself is silent.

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
import { spawnSync } from 'node:child_process';
import { webcrypto } from 'node:crypto';
import { fileURLToPath } from 'node:url';

const PROVES = ['ops/scheduler_worker/*', 'ops/scheduler_parts/silence.js', 'ops/scheduler_trigger.py'];

const ROOT = new URL('../../../', import.meta.url);
const REPOSITORY = 'zohelo/zohelo-data';
const RSA = { name: 'RSASSA-PKCS1-v1_5', modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]), hash: 'SHA-256' };
const pair = await webcrypto.subtle.generateKey(RSA, true, ['sign', 'verify']);
const pem = Buffer.from(await webcrypto.subtle.exportKey('pkcs8', pair.privateKey)).toString('base64');
const APP_PRIVATE_KEY = ['-----BEGIN PRIVATE', 'KEY-----\n'].join(' ') + pem + ['\n-----END PRIVATE', 'KEY-----'].join(' ');

const line = (source, start, result = 'good') => ({ run: result === 'not started' ? '' : '1', source, start, end: start, result, reason: '' });
const FRESH = { made: '2026-12-29T03:17Z', newest_record: '2026-12-29T03:12Z', sources: [] };
const SILENT = { made: '2026-12-26T10:00Z', newest_record: '2026-12-26T09:50Z', sources: [] };
const OTHERS = [line('nbp', '2026-12-29T03:12Z'), line('gus', '2026-12-28T20:00Z')];
const LATE = line('eurostat', '2026-12-28T03:10Z', 'not started');

/** GitHub and the storage for the clock. */
function world(health, runs, issues = []) {
  const made = { issues: issues.map((title, n) => ({ number: n + 1, title, state: 'open', labels: [{ name: 'alert' }] })), dispatched: 0, permissions: {} };
  const files = { '_control/health.json': health, '_control/runs.json': { made: '', runs } };
  made.refuse = false;
  made.env = {
    GITHUB_REPOSITORY: REPOSITORY, WORKFLOW: 'pipeline.yml', REF: 'main', SOURCE: 'platform', RUN: 'scheduler: dispatch due runs',
    APP_CLIENT_ID: 'app', APP_PRIVATE_KEY,
    LAKEHOUSE: {
      async get(key) {
        if (made.refuse) throw new Error('storage does not answer');
        return files[key] ? { text: async () => JSON.stringify(files[key]), json: async () => structuredClone(files[key]) } : null;
      },
    },
  };
  made.fetch = async (address, init = {}) => {
    const url = new URL(address);
    const path = url.pathname.replace(`/repos/${REPOSITORY}`, '');
    const method = init.method || 'GET';
    const body = init.body ? JSON.parse(init.body) : null;
    const answer = (value, status = 200) => new Response(value === null ? null : JSON.stringify(value), { status });
    if (path === '/installation') return answer({ id: 5 });
    if (path === '/app/installations/5/access_tokens') {
      made.permissions = body.permissions;
      return answer({ token: 'made-up' }, 201);
    }
    if (path.endsWith('/dispatches')) {
      made.dispatched += 1;
      return answer(null, 204);
    }
    if (path === '/issues' && method === 'POST') {
      made.issues.push({ number: made.issues.length + 1, state: 'open', ...body, labels: (body.labels || []).map((name) => ({ name })) });
      return answer(made.issues.at(-1), 201);
    }
    if (path === '/issues') {
      const state = url.searchParams.get('state') || 'open';
      const label = url.searchParams.get('labels');
      const size = Number(url.searchParams.get('per_page') || 30);
      const page = Number(url.searchParams.get('page') || 1);
      const found = made.issues.filter((i) => (state === 'all' || i.state === state) && (!label || i.labels.some((l) => l.name === label)));
      return answer(found.reverse().slice((page - 1) * size, page * size));
    }
    const number = Number(/^\/issues\/(\d+)/.exec(path)?.[1]);
    if (path.endsWith('/comments')) return answer({}, 201);
    if (number && method === 'PATCH') return answer(Object.assign(made.issues[number - 1], body));
    return answer({ message: `not known: ${method} ${path}` }, 404);
  };
  return made;
}

let copy = 0;
/** One look of the clock at this time. */
async function look(there, time) {
  const real = globalThis.fetch;
  globalThis.fetch = there.fetch;
  try {
    copy += 1;
    const clock = await import(`${new URL('ops/scheduler_worker/src/index.js', ROOT).href}?${copy}`);
    const waits = [];
    await clock.default.scheduled({ scheduledTime: Date.parse(`${time}:00Z`), cron: '17,47 * * * *' }, there.env, { waitUntil: (p) => waits.push(p) });
    await Promise.all(waits);
    return '';
  } catch (error) {
    return `, fails: ${error.message}`;
  } finally {
    globalThis.fetch = real;
  }
}

/** New alerts after looks at these times; `known`: titles of alerts that are open already. */
async function alerts(health, runs, times, known = []) {
  const there = world(health, runs, known);
  let fault = '';
  for (const time of times) fault += await look(there, time);
  const fresh = there.issues.slice(known.length).filter((i) => i.labels.some((l) => l.name === 'alert'));
  return { there, fault, text: `${fresh.length} new alert${fresh.length === 1 ? '' : 's'}`, titles: fresh.map((i) => i.title) };
}

const told = async (...given) => {
  const { text, titles, fault } = await alerts(...given);
  return [text, ...titles].join(' | ') + fault;
};

async function permissions() {
  const there = world(FRESH, OTHERS);
  await look(there, '2026-12-29T03:20');
  return `actions ${there.permissions.actions}, issues ${there.permissions.issues}, started ${there.dispatched}`;
}

async function unreadable() {
  const there = world(FRESH, OTHERS);
  there.refuse = true;
  const fault = await look(there, '2026-12-29T03:20');
  return `started ${there.dispatched}${fault}`;
}

async function closed(titles, health, runs) {
  const { there } = await alerts(health, runs, ['2026-12-29T03:20'], titles);
  return there.issues.filter((i) => i.state === 'open').map((i) => i.title).join(' | ') || 'none open';
}

/** The count at GitHub in Python: `clock` of the runs were started by the clock. */
function counted(runs, clock) {
  const code = `
import contextlib, io, os
from datetime import UTC, datetime, timedelta
from ops.proof.github import GitHub
from ops import scheduler_trigger
now = datetime.now(UTC)
bots = [{"login": "github-actions[bot]"}, {"login": "zohelo-automation[bot]"}]
runs = []
for n in range(${runs}):
    own = n % ${Math.max(1, Math.floor(runs / Math.max(1, clock)))} == 0 and n // ${Math.max(1, Math.floor(runs / Math.max(1, clock)))} < ${clock}
    at = (now - timedelta(minutes=5 + n * 1400 / ${runs})).strftime("%Y-%m-%dT%H:%M:%SZ")
    title = "Pipeline · platform · scheduler: dispatch due runs" if own else "Pipeline · nbp · bronze: load"
    runs.append({"id": 1000 + n, "created_at": at, "display_title": title, "triggering_actor": bots[own], "actor": bots[own]})
runs.append({"id": 1, "created_at": (now - timedelta(minutes=3)).strftime("%Y-%m-%dT%H:%M:%SZ"), "display_title": "Pipeline · platform · scheduler: dispatch due runs", "triggering_actor": {"login": "someone"}})
said = io.StringIO()
with GitHub(runs=runs), contextlib.redirect_stdout(said):
    count = scheduler_trigger.heartbeat_count()
    code = scheduler_trigger.heartbeat()
print("found", f"count {count}, {'1 alert' if code else 'no alert'}" + (": the clock is silent" if "the clock is silent" in said.getvalue() else ""))
`;
  return python(code);
}

/** The settings that wrangler gets. */
function deployed() {
  const code = `
import subprocess, tomllib
from pathlib import Path
from unittest import mock
from ops import scheduler_trigger
seen = []
def run(command, **given):
    config = Path(command[command.index("--config") + 1])
    seen.append(tomllib.loads(config.read_text())["r2_buckets"][0])
    main = config.parent / "src/index.js"
    seen.append(main.exists() and all((main.parent / line.split("'")[1] if "'" in line else main.parent / line.split('"')[1]).resolve().exists() for line in main.read_text().splitlines() if line.startswith("import ")))
    return subprocess.CompletedProcess(command, 0, "Version ID", "")
with mock.patch("subprocess.run", run):
    scheduler_trigger.deploy()
print("found", f"{seen[0]['binding']} is {seen[0]['bucket_name']}, files {'there' if seen[1] else 'missing'}")
`;
  return python(code);
}

function python(code) {
  const names = ['PLATFORM_DEPLOY_TOKEN', 'PLATFORM_ACCOUNT_ID', 'GITHUB_TOKEN'];
  const env = { ...process.env, PYTHONPATH: '.', STORAGE_LAKEHOUSE_BUCKET_NAME: 'bucket-of-the-proof', ...Object.fromEntries(names.map((n) => [n, 'x'])) };
  const done = spawnSync('python3', ['-c', code], { cwd: fileURLToPath(ROOT), env, encoding: 'utf8', timeout: 60000 });
  return /^found (.*)$/m.exec(done.stdout)?.[1] ?? `broke: ${(done.stderr || done.stdout).trim().split('\n').at(-1)}`;
}

const NAME = 'S-OPER-008';
const NOTHING = 'Nothing has run since 2026-12-26 10:00';
const cases = [
  [`${NAME}-1 made 2026-12-26 10:00, now 2026-12-27 11:00`, await told(SILENT, OTHERS, ['2026-12-27T11:00']), `1 new alert | ${NOTHING}`],
  [`${NAME}-1 made less than 24 hours ago`, await told(SILENT, OTHERS, ['2026-12-27T09:49']), '0 new alerts'],
  [`${NAME}-1 made now, but no record is newer`, await told({ ...FRESH, newest_record: '2026-12-28T02:00Z' }, [], ['2026-12-29T03:20']), '1 new alert | Nothing has run since 2026-12-28 02:00'],
  [`${NAME}-1 everything runs`, await told(FRESH, OTHERS, ['2026-12-29T03:20']), '0 new alerts'],
  [`${NAME}-1 the rights of the clock`, await permissions(), 'actions write, issues write, started 1'],
  [`${NAME}-1 the storage does not answer`, await unreadable(), 'started 1, fails: storage does not answer'],
  [`${NAME}-1 the settings of the clock`, deployed(), 'LAKEHOUSE is bucket-of-the-proof, files there'],
  [`${NAME}-1 nothing runs, a source is late too`, await told(SILENT, [LATE], ['2026-12-29T03:20']), `1 new alert | ${NOTHING}`],
  [`${NAME}-2 alert already open`, await told(SILENT, OTHERS, ['2026-12-27T12:00'], [NOTHING]), '0 new alerts'],
  [`${NAME}-2 one hour later`, await told(SILENT, OTHERS, ['2026-12-27T11:00', '2026-12-27T12:00', '2026-12-27T13:00']), `1 new alert | ${NOTHING}`],
  [`${NAME}-2 among 120 other alerts`, await told(SILENT, OTHERS, ['2026-12-27T12:00'], [NOTHING, ...Array(120).fill('nbp failed')]), '0 new alerts'],
  [`${NAME}-3 eurostat due Mon 03:10, now Tue 03:20`, (await alerts(FRESH, [...OTHERS, LATE], ['2026-12-29T03:20'])).titles.map((t) => `alert: ${t}`).join(' | '), 'alert: eurostat has not started since Mon 03:10'],
  [`${NAME}-3 it has started since`, await told(FRESH, [...OTHERS, line('eurostat', '2026-12-28T20:00Z'), LATE], ['2026-12-29T03:20']), '0 new alerts'],
  [`${NAME}-3 two sources, looked at twice`, await told(FRESH, [LATE, line('nbp', '2026-12-28T01:00Z', 'not started')], ['2026-12-29T03:20', '2026-12-29T03:50']), '2 new alerts | eurostat has not started since Mon 03:10 | nbp has not started since Mon 01:00'],
  [`${NAME}-3 good again, others stay`, await closed([NOTHING, 'eurostat has not started since Mon 03:10', 'nbp has not started since Mon 01:00', 'gus failed'], FRESH, [...OTHERS, LATE]), 'eurostat has not started since Mon 03:10 | gus failed'],
  [`${NAME}-4 1,161 runs, 40 by the clock`, counted(1161, 40), 'count 40, no alert'],
  [`${NAME}-5 0 starts by the clock`, counted(30, 0), 'count 0, 1 alert: the clock is silent'],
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
