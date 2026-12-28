// Trial of Haiku as reviewer: every question in ./questions is sent once, inside the frame of frame.md.
// No code of the product runs here: the job reads text files and asks the model.
import { readFileSync, readdirSync, mkdirSync, writeFileSync } from 'node:fs';
import { join, dirname, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const { claude, signOf } = await import(pathToFileURL(resolve('.line/dist/src/claude.js')).href);
const mode = readFileSync(join(here, 'GO'), 'utf8').trim().split(/\s+/)[0];
const frame = readFileSync(join(here, 'frame.md'), 'utf8');
const sign = signOf(process.env.CLAUDE_SIGN ?? '');
if (!sign) throw new Error('the sign-in data of the run is missing');
const limit = Number(process.env.TRIAL_LIMIT ?? '0.38');
const c = claude('claude-haiku-5-5', sign, { url: process.env.ACTIONS_ID_TOKEN_REQUEST_URL, token: process.env.ACTIONS_ID_TOKEN_REQUEST_TOKEN }, limit);
await c.ready();
console.log('signed in');

let ids = readdirSync(join(here, 'questions')).filter((f) => f.endsWith('.txt')).map((f) => f.slice(0, -4)).sort();
if (mode === 'smoke') ids = ids.filter((id) => id === 'CAT-005');
else if (mode !== 'all') {
  console.log(`GO says "${mode}": nothing is asked`);
  process.exit(0);
}
const out = join(here, 'out');
mkdirSync(out, { recursive: true });
const verdictOf = (t) => (/VERDICT:\s*CANNOT/i.test(t) || /^@@@ cannotDo/m.test(t) ? 'CANNOT' : /VERDICT:\s*CAN BE DONE/i.test(t) ? 'CAN' : 'UNCLEAR');
const rows = [];
let next = 0;
let stop = false;
const worker = async () => {
  while (!stop) {
    const id = ids[next++];
    if (!id) return;
    const material = readFileSync(join(here, 'questions', `${id}.txt`), 'utf8');
    try {
      const a = await c.ask(frame.replace('{{MATERIAL}}', () => material), 'medium');
      writeFileSync(join(out, `${id}.md`), a.text);
      rows.push({ id, verdict: verdictOf(a.text), tokens: a.tokens, chars: a.text.length });
      console.log(id, verdictOf(a.text), a.tokens);
    } catch (e) {
      const why = String(e?.message ?? e).slice(0, 300);
      rows.push({ id, error: why });
      console.log(id, 'ERROR', why);
      if (/money/.test(why)) stop = true;
    }
  }
};
await Promise.all([worker(), worker(), worker()]);
rows.sort((a, b) => a.id.localeCompare(b.id));
writeFileSync(join(out, '_summary.json'), JSON.stringify({ mode, limit, used: c.used, rows }, null, 1));
console.log('used', JSON.stringify(c.used));
