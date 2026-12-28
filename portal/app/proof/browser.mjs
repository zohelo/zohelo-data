/*
What the scenario checks of the screens share. It stands directly in the folder proof, so it is a tool and no check.

  import { Cases, mount, portal, standIns } from "../browser.mjs";

  mount({ page, entry, files, answers, now, stopped, width, height, standIns, extra, visit })
      builds one page, or the program text `entry`, and opens it in Chromium on this machine. The frame around it and the
      other pages are left out. A part of the shell that is not written yet gets a stand-in with its agreed name (.assembly/agreed/).
  portal({ files, answers, now, width, height, visit, engine, env, more })
      builds the whole portal the way it is put online and opens it. `more` is program text that is added to src/main.tsx in a
      copy, so that a check can call a function that no page uses yet.

  files      the storage of the lakehouse, address to content: { "_control/health.json": {...} }. `landing` holds the
             original files. The functions in portal/app/functions/api answer from it. BROKEN as content: cannot be read.
  extra      { "files/page.tsx": text }: more files below src, in a copy of the portal.
  answers    (path, request) => Response or undefined; comes before the functions, for example a 503.
  now        the clock of the browser; the time runs on from there, and clock.runFor(ms) lets it jump. With `stopped` it
             stands one second after `now` and moves only by clock.runFor(ms).
  visit      the address to open.

Both give { page, address, requests, strangers, errors, text(), close() }: page is the one of Playwright, requests are the
addresses that were asked for, strangers those of other servers, which are refused, text() is everything that can be read, with single spaces.
*/
import { execFileSync, spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { cpSync, existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, renameSync, rmSync, statSync, symlinkSync, writeFileSync } from "node:fs";
import { createServer } from "node:http";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import { basename, dirname, extname, join, relative } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { brotliDecompressSync } from "node:zlib";

export const APP = fileURLToPath(new URL("..", import.meta.url));
export const ROOT = fileURLToPath(new URL("../../..", import.meta.url));
const SRC = join(APP, "src");
/** The engine that is used when a check names none; ops/proof/run.py sets it for a proof that says "engines: all". */
const ENGINE = process.env.PROOF_ENGINE ?? "chromium";
/** What a function writes to its log is no result of a check. */
console.error = () => undefined;
const need = createRequire(join(APP, "package.json"));
/** The content of a file in the storage that is there and cannot be read. */
export const BROKEN = Symbol("cannot be read");

/** The errors that the opened pages wrote; the last one is printed with a case that broke. */
const faults = [];

/** Collects the cases and prints them the way the line reads them; `found` is a value or a function that gives it. */
export class Cases {
  count = 0;
  failed = 0;

  async same(scenario, words, found, expected) {
    this.count += 1;
    let value;
    try {
      value = typeof found === "function" ? await found() : found;
    } catch (error) {
      value = `broke: ${String(error?.message ?? error).split("\n").slice(0, 4).join(" ").replace(/\u001b\[\d+m/g, "").slice(0, 700)}`;
      if (faults.length) value += ` The page wrote: ${faults.at(-1).slice(0, 300)}`;
    }
    const signs = await strays();
    if (signs.length) value = { value, "signs of the program that stand on the page": signs };
    const right = JSON.stringify(value) === JSON.stringify(expected);
    if (!right) this.failed += 1;
    if (!right) await pictures(this.failed);
    console.log(`${right ? "ok" : "FAILED"} ${scenario} ${words}`);
    if (!right) console.log(`  expected ${JSON.stringify(expected)}, found ${JSON.stringify(value)}`);
  }

  /** Closes what is open. */
  close = () => closeAll();

  /** Prints the count, closes what is open and ends the check. */
  async end() {
    await closeAll();
    console.log(`${this.count} cases, ${this.failed} failed`);
    process.exitCode = this.failed || !this.count ? 1 : 0;
  }
}

/** A value that is made when it is first asked for; when that breaks, every asker gets the same fault. */
export function once(make) {
  let made;
  return () => (made ??= Promise.resolve().then(make));
}

/** "a b" for a text with line breaks and several spaces. */
export const plain = (text) => String(text ?? "").replace(/[\s\u00a0\u202f]+/g, " ").trim();

/** What sticks out of the window: the width of the page when it can be scrolled sideways, and the texts that are cut. */
export const cutOff = (page) =>
  page.evaluate(() => {
    const wide = document.documentElement.scrollWidth > window.innerWidth ? [`the page is ${document.documentElement.scrollWidth} wide`] : [];
    const cut = [...document.querySelectorAll("body *")].filter((e) => {
      if (e.childElementCount || !e.textContent.trim() || !e.checkVisibility()) return false;
      for (let p = e; p; p = p.parentElement) if (p.offsetWidth <= 1 || p.offsetHeight <= 1) return false; // for screen readers only
      for (let p = e.parentElement; p; p = p.parentElement) if (/auto|scroll/.test(getComputedStyle(p).overflowX) && p !== document.documentElement) return false; // a table with its own bar
      const box = e.getBoundingClientRect();
      return box.right > window.innerWidth + 0.5 || box.left < -0.5;
    });
    return [...wide, ...cut.map((e) => e.textContent.trim()).slice(0, 5)];
  });

const pages = new Set();
/** Texts such as "=" or "}" that a slip in the program left on an open page; every case looks for them. */
async function strays() {
  const found = await Promise.all([...pages].map((page) => page.evaluate(() => {
    const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, (n) => (n.parentElement.closest("script, style, pre, code, input, textarea, td, .monaco-editor") ? 2 : 1));
    const all = [];
    while (walk.nextNode()) if (/^\s*(=|[{}<>;]\s*$|undefined\b|null\b|NaN\b|\[object )/.test(walk.currentNode.data)) all.push(walk.currentNode.data.trim());
    return all;
  }).catch(() => [])));
  return [...new Set(found.flat())];
}

/** Stores a picture of every open page of a failed case in the folder PROOF_PICTURES, when the check names one. */
async function pictures(number) {
  const folder = process.env.PROOF_PICTURES;
  if (!folder) return;
  mkdirSync(folder, { recursive: true });
  const name = `${basename(process.argv[1] ?? "proof", ".mjs")}-${ENGINE}-${number}`;
  await Promise.all([...pages].map((page, i) => page.screenshot({ path: join(folder, `${name}${i ? `-${i + 1}` : ""}.png`) }).catch(() => undefined)));
}

const opened = [];
async function closeAll() {
  for (const close of opened.splice(0).reverse()) await close().catch(() => undefined);
}

/** A proof reaches no other machine: its settings name a proxy that does not answer. Only what installs packages and browsers goes around it. */
const outside = () => Object.fromEntries(Object.entries(process.env).filter(([name]) => !/^(https?|all|no)_proxy$/i.test(name)));

/** The packages of the portal, as package-lock.json names them. */
export function packages() {
  const kept = join(APP, "node_modules/.package-lock.json");
  const list = (path) => JSON.parse(readFileSync(path, "utf8")).packages;
  if (existsSync(kept)) {
    const there = list(kept);
    const wanted = Object.entries(list(join(APP, "package-lock.json"))).filter(([name, p]) => name && !p.optional);
    if (wanted.every(([name, p]) => there[name]?.version === p.version)) return;
  }
  const done = spawnSync("npm", ["ci", "--ignore-scripts", "--no-audit", "--no-fund"], { cwd: APP, encoding: "utf8", env: outside() });
  if (done.status) throw new Error(`the packages of the portal do not install: ${done.stderr.slice(-400)}`);
}

const ready = once(packages);
const load = async (name) => {
  await ready();
  return import(pathToFileURL(need.resolve(name)).href);
};

/** Stand-ins for parts that another issue writes, with the names in .assembly/agreed/. */
export const standIns = {
  "shell/StateMark.tsx": `
    const WORDS = { good: "Good", late: "Late", failed: "Failed", hold: "On hold", unknown: "Not known" };
    export default ({ state, since }) => <span data-state={state}>{WORDS[state]}{since ? " since " + since : ""}</span>;`,
  "shell/Message.tsx": `
    export default ({ what, empty, details, onRetry }) => empty ? <p>{what}</p> : <div role="alert"><p>{what + " Your data is safe. Try again."}</p>
      {details && <details><summary>Details</summary>{details}</details>}
      {onRetry && <button onClick={onRetry}>Try again</button>}</div>;`,
  "shell/Waiting.tsx": `
    export default ({ what, progress, onStop }) => <div role="status">{what}{progress === undefined ? "" : " " + Math.round(progress * 100) + " percent"}
      {onStop && <button onClick={onStop}>Stop</button>}</div>;`,
  "shell/pages.ts": `export const pages = []; export const mainPlaces = [];`,
  "catalogue/origin/Origin.tsx": `export default ({ name }) => <p>{"Origin of " + name}</p>;`,
  "explorer/Frame.tsx": `export default ({ children }) => <div>{children}</div>;`,
};

const PROGRAM = [".tsx", ".ts", "/index.ts"];
/** Gives the stand-in for a file below src that does not exist yet. */
const pretend = (texts, src, only) => ({
  name: "stand-ins",
  enforce: "pre",
  resolveId(name, from) {
    const base = name.startsWith("@/") ? join(src, name.slice(2)) : name.startsWith(".") && from ? join(dirname(from.split("?")[0]), name) : name;
    if (!base.startsWith(src)) return undefined;
    if (only && base === join(src, "pages/Home")) return `${base}.tsx?left-out`;
    const paths = ["", ...PROGRAM].map((ending) => base + ending);
    if (paths.some((p) => existsSync(p) && statSync(p).isFile())) return undefined;
    return paths.find((p) => texts[relative(src, p)] !== undefined);
  },
  load(id) {
    if (id.endsWith("?left-out")) return "export default () => null;";
    // Of the other pages only the address and the name are needed, for the list of pages.
    if (only && id.endsWith("/page.tsx") && !only.includes(relative(src, id)) && existsSync(id)) return `export const page = ${/export const page\b[^=]*=\s*(\{[\s\S]*?\})/.exec(readFileSync(id, "utf8"))?.[1] ?? "{}"}; export default () => null;`;
    return existsSync(id) ? undefined : texts[relative(src, id)];
  },
});

/**
 * A copy of the portal with more files below src, for what is found by its place. With pages of its own (`alone`) it has only
 * these, so that later pages change nothing.
 */
function copyWith(extra, alone) {
  const app = mkdtempSync(join(tmpdir(), "app-"));
  opened.push(async () => rmSync(app, { recursive: true, force: true }));
  for (const part of ["src", "package.json", "tsconfig.json", "tsconfig.app.json", "tsconfig.node.json"]) cpSync(join(APP, part), join(app, part), { recursive: true });
  symlinkSync(join(APP, "node_modules"), join(app, "node_modules"));
  if (alone) for (const f of readdirSync(join(app, "src"), { recursive: true })) if (f.endsWith("page.tsx")) rmSync(join(app, "src", f));
  for (const [path, text] of Object.entries(extra)) {
    mkdirSync(dirname(join(app, "src", path)), { recursive: true });
    writeFileSync(join(app, "src", path), text);
  }
  return app;
}

const DEFINE = {
  __DUCK_UI_VERSION__: '"proof"',
  __DUCK_UI_RELEASE_DATE__: '"2026-12-27"',
  __DUCK_UI_BUILD_DUCKDB_CDN_ONLY__: "false",
  "import.meta.env.DUCK_UI_R2_API_BASE": '"/api"',
};

const entryOf = (page) => `
import "@/shell/pages";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Routes, Route, useLocation } from "react-router";
import { ThemeProvider } from "@/components/theme/theme-provider";
import Page, { page } from "@/${page.replace(/^src\//, "").replace(/\.tsx$/, "")}";
const Other = () => { const at = useLocation(); return <p data-other>{"opened " + at.pathname + at.search}</p>; };
createRoot(document.getElementById("root")!).render(
  <BrowserRouter><ThemeProvider defaultTheme="light" storageKey="vite-ui-theme"><main><Routes>
    <Route path={page.address} element={<Page />} /><Route path="*" element={<Other />} />
  </Routes></main></ThemeProvider></BrowserRouter>
);`;

/** Builds a page or a program text into a folder of its own. */
async function bundle(entry, texts, extra, only) {
  await ready();
  const app = extra ? copyWith(extra, !only && Object.keys(extra).some((f) => f.endsWith("page.tsx"))) : APP.replace(/\/$/, "");
  const src = join(app, "src");
  const { build } = await load("vite");
  const { default: tailwind } = await load("@tailwindcss/vite");
  const out = mkdtempSync(join(tmpdir(), "screen-"));
  opened.push(async () => rmSync(out, { recursive: true, force: true }));
  try {
    await build({
      root: app,
      configFile: false,
      logLevel: "silent",
      publicDir: false,
      resolve: { alias: { "@": src } },
      plugins: [pretend({ ...texts, "proof-entry.tsx": `import "@/index.css";\n${entry}` }, src, only), tailwind()],
      define: DEFINE,
      esbuild: { jsx: "automatic" },
      build: { outDir: out, emptyOutDir: true, minify: false, target: "esnext", assetsInlineLimit: 0, reportCompressedSize: false, rollupOptions: { input: { screen: join(src, "proof-entry.tsx") }, output: { entryFileNames: "screen.js" } } },
    });
  } catch (error) {
    throw new Error(`it cannot be built: ${error.message.replaceAll(app, "")}`, { cause: error });
  }
  const css = readdirSync(join(out, "assets"), { recursive: true }).filter((f) => f.endsWith(".css"));
  writeFileSync(
    join(out, "index.html"),
    `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>proof</title>${css.map((f) => `<link rel="stylesheet" href="/assets/${f}">`).join("")}</head><body><div id="root"></div><script type="module" src="/screen.js"></script></body></html>`
  );
  return out;
}

/** The extensions of DuckDB that a build asks for: Parquet is the real one, any other only says its address. */
export const extension = (path) => (path.endsWith("/parquet.duckdb_extension.wasm") ? brotliDecompressSync(readFileSync(join(ROOT, "ops/proof/samples/duckdb/parquet.duckdb_extension.wasm.br"))) : Buffer.from(`stand-in of ${path}`));

/** The whole portal, built once for the same program files. From PORT-013 on a build asks DUCK_UI_DUCKDB_EXTENSIONS_URL for extensions. */
export async function built(env = {}, more = "") {
  await ready();
  const { build, loadConfigFromFile } = await load("vite");
  let root = APP;
  const hash = createHash("sha256").update(JSON.stringify([env, more]));
  const files = readdirSync(APP, { recursive: true }).filter((f) => !/^(node_modules|dist|proof|a11y)(\/|$)/.test(f) && statSync(join(APP, f)).isFile());
  for (const f of files.sort()) hash.update(f).update(readFileSync(join(APP, f)));
  const out = join(tmpdir(), `portal-${hash.digest("hex").slice(0, 20)}`);
  if (existsSync(join(out, "index.html"))) return out;
  const made = mkdtempSync(join(tmpdir(), "portal-new-"));
  if (more) {
    root = mkdtempSync(join(tmpdir(), "app-"));
    opened.push(async () => rmSync(root, { recursive: true, force: true }));
    for (const f of files) cpSync(join(APP, f), join(root, f));
    symlinkSync(join(APP, "node_modules"), join(root, "node_modules"));
    writeFileSync(join(root, "src/main.tsx"), `${readFileSync(join(APP, "src/main.tsx"), "utf8")}\n${more}`);
  }
  const before = { ...process.env };
  const shop = createServer((incoming, outgoing) => outgoing.writeHead(200).end(extension(incoming.url)));
  await new Promise((done) => shop.listen(0, "127.0.0.1", done));
  Object.assign(process.env, { DUCK_UI_BASEPATH: "/", DUCK_UI_R2_API_BASE: "/api", DUCK_UI_DUCKDB_EXTENSIONS_URL: `http://127.0.0.1:${shop.address().port}`, ...env });
  try {
    const { config } = await loadConfigFromFile({ command: "build", mode: "production" }, join(root, "vite.config.ts"));
    await build({ ...config, root, configFile: false, logLevel: "silent", build: { ...config.build, outDir: made, emptyOutDir: true, minify: false, reportCompressedSize: false } });
  } catch (error) {
    rmSync(made, { recursive: true, force: true });
    throw new Error(`the portal cannot be built: ${error.message.replaceAll(root, "").replaceAll(APP, "")}`, { cause: error });
  } finally {
    process.env = before;
    shop.close();
  }
  mkdirSync(dirname(out), { recursive: true });
  if (existsSync(out)) rmSync(out, { recursive: true });
  renameSync(made, out);
  return out;
}

const bytes = (content) => (Buffer.isBuffer(content) ? content : Buffer.from(typeof content === "string" ? content : JSON.stringify(content)));

/** A bucket of R2 with the parts of its interface that the portal uses. `asked` collects the addresses that were read. */
export function bucket(files = {}, asked = []) {
  const about = (key) => {
    if (files[key] === undefined) return null;
    if (files[key] === BROKEN) throw new Error("the storage does not answer");
    const all = bytes(files[key]);
    const etag = createHash("md5").update(all).digest("hex");
    return { all, key, size: all.length, etag, httpEtag: `"${etag}"`, uploaded: new Date("2026-12-27T05:00:00Z"), httpMetadata: {}, writeHttpMetadata: (h) => h.set("content-type", TYPES[extname(key)] ?? "application/octet-stream") };
  };
  return {
    async head(key) {
      return about(key);
    },
    async get(key, { range } = {}) {
      asked.push(key);
      const it = about(key);
      if (!it) return null;
      const part = range ? it.all.subarray(range.offset ?? 0, (range.offset ?? 0) + (range.length ?? it.size)) : it.all;
      return { ...it, body: part, text: async () => part.toString("utf8"), json: async () => JSON.parse(part.toString("utf8")), arrayBuffer: async () => part.buffer.slice(part.byteOffset, part.byteOffset + part.length) };
    },
    async list({ prefix = "", limit = 1000, cursor, delimiter } = {}) {
      asked.push(`${prefix}*`);
      const keys = Object.keys(files).filter((k) => k.startsWith(prefix)).sort();
      if (keys.some((k) => files[k] === BROKEN && k === prefix)) throw new Error("the storage does not answer");
      const deep = delimiter ? keys.filter((k) => !k.slice(prefix.length).includes(delimiter)) : keys;
      const from = Number(cursor ?? 0);
      const objects = deep.slice(from, from + limit).map((key) => ({ key, size: files[key] === BROKEN ? 0 : bytes(files[key]).length, uploaded: new Date("2026-12-27T05:00:00Z") }));
      const folders = delimiter ? [...new Set(keys.filter((k) => k.slice(prefix.length).includes(delimiter)).map((k) => prefix + k.slice(prefix.length).split(delimiter)[0] + delimiter))] : [];
      return { objects, delimitedPrefixes: folders, truncated: from + limit < deep.length, cursor: from + limit < deep.length ? String(from + limit) : undefined };
    },
  };
}

/** The storage behind the portal, as the functions get it. */
export const environment = ({ files = {}, landing = {}, env = {} } = {}, asked = []) => ({
  LAKEHOUSE: bucket(files, asked),
  LANDING: bucket(landing, asked),
  DOWNLOAD_SIGNING_KEY: "only-for-the-proof",
  PORTAL_SIGNIN_ALLOWED_EMAILS: "owner@example.com",
  ...env,
});

const PAGES = join(APP, "functions");
/** The file of a function for an address, found as Cloudflare Pages does: the name itself, [name], [[name]]. */
function functionFor(path) {
  const parts = path.split("/").filter(Boolean);
  let folder = PAGES;
  const params = {};
  for (let i = 0; i < parts.length; i++) {
    const last = i === parts.length - 1;
    const names = existsSync(folder) ? readdirSync(folder) : [];
    if (last && names.includes(`${parts[i]}.js`)) return { file: join(folder, `${parts[i]}.js`), params };
    if (names.includes(parts[i])) {
      folder = join(folder, parts[i]);
      if (last && existsSync(join(folder, "index.js"))) return { file: join(folder, "index.js"), params };
      if (!last || !statSync(folder).isDirectory()) continue;
    }
    const one = last && names.find((n) => /^\[[^[\]]+\]\.js$/.test(n));
    if (one) return { file: join(folder, one), params: { ...params, [one.slice(1, -4)]: decodeURIComponent(parts[i]) } };
    break;
  }
  const rest = existsSync(join(PAGES, parts[0] ?? "")) && readdirSync(join(PAGES, parts[0] ?? "")).find((n) => /^\[\[.+\]\]\.js$/.test(n));
  return rest ? { file: join(PAGES, parts[0], rest), params: { [rest.slice(2, -5)]: parts.slice(1) } } : undefined;
}

const packed = {};
const storages = new WeakMap();
/** A function with all that it takes, loaded once for every storage: what it keeps in memory belongs to one server. */
async function functionOf(file, storage) {
  if (!storages.has(storage)) storages.set(storage, storages.count = (storages.count ?? 0) + 1);
  packed[file] ??= (async () => {
    const { rollup } = await load("rollup");
    const out = join(mkdtempSync(join(tmpdir(), "function-")), "function.mjs");
    opened.push(async () => rmSync(dirname(out), { recursive: true, force: true }));
    const made = await rollup({ input: file, external: (id) => !/^[./]/.test(id), logLevel: "silent" });
    await made.write({ file: out, format: "es", inlineDynamicImports: true });
    return pathToFileURL(out).href;
  })();
  return import(`${await packed[file]}?storage=${storages.get(storage)}`);
}

/** What the server of the portal answers to one request, behind the door. */
export async function ask(path, storage, init = {}, asked = []) {
  const url = new URL(path, "https://data.zohelo.com");
  const found = functionFor(url.pathname);
  if (!found) return new Response("no function for this address", { status: 404 });
  const module = await functionOf(found.file, storage);
  const request = new Request(url, { ...init, headers: { "cf-access-authenticated-user-email": "owner@example.com", ...init.headers } });
  const method = `onRequest${request.method[0]}${request.method.slice(1).toLowerCase()}`;
  const handler = module[method] ?? (request.method === "HEAD" ? module.onRequestGet : undefined) ?? module.onRequest;
  if (!handler) return new Response("method not allowed", { status: 405 });
  return handler({ request, env: environment(storage, asked), params: found.params, data: {}, next: async () => new Response("not found", { status: 404 }), waitUntil() {} });
}

const TYPES = { ".html": "text/html; charset=utf-8", ".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css", ".json": "application/json", ".svg": "image/svg+xml", ".png": "image/png", ".ico": "image/x-icon", ".wasm": "application/wasm", ".ttf": "font/ttf", ".parquet": "application/vnd.apache.parquet", ".csv": "text/csv; charset=utf-8" };

/** Serves a built folder with the functions; an unknown address gets the page, as on Cloudflare Pages. */
async function serve(folder, storage, answers, headers = {}) {
  const requests = [];
  const asked = [];
  const server = createServer(async (incoming, outgoing) => {
    const path = incoming.url ?? "/";
    requests.push(path);
    try {
      const url = new URL(path, "http://localhost");
      const kept = Object.fromEntries(["range", "accept", "content-type"].filter((h) => incoming.headers[h]).map((h) => [h, incoming.headers[h]]));
      let answer = await answers?.(path, incoming);
      if (!answer && url.pathname.startsWith("/api/")) answer = await ask(path, storage, { method: incoming.method, headers: { ...kept, host: incoming.headers.host } }, asked);
      if (answer) {
        // A link that the server signs names the address it was asked at.
        const body = Buffer.from((await answer.arrayBuffer()));
        const text = /json/.test(answer.headers.get("content-type") ?? "") ? Buffer.from(body.toString("utf8").replaceAll("https://data.zohelo.com/", `http://${incoming.headers.host}/`)) : body;
        const all = Object.fromEntries([...answer.headers].filter(([h]) => h !== "content-length"));
        outgoing.writeHead(answer.status, { ...headers, ...all, "content-length": text.length }).end(text);
        return;
      }
      const wanted = join(folder, decodeURIComponent(url.pathname));
      const file = wanted.startsWith(folder) && existsSync(wanted) && statSync(wanted).isFile() ? wanted : join(folder, "index.html");
      outgoing.writeHead(200, { ...headers, "content-type": TYPES[extname(file)] ?? "application/octet-stream" }).end(readFileSync(file));
    } catch (error) {
      outgoing.writeHead(500, { "content-type": "text/plain" }).end(`the function broke: ${error.message}`);
    }
  });
  await new Promise((done) => server.listen(0, "127.0.0.1", done));
  opened.push(() => new Promise((done) => (server.closeAllConnections(), server.close(done))));
  return { address: `http://localhost:${server.address().port}`, requests, asked };
}

const browsers = {};
/** What an engine was started with, for a program that starts it by itself. */
export const launched = {};
/** Chromium, Firefox or WebKit; Chromium also as the Chrome of this machine. */
export async function browser(engine = ENGINE) {
  browsers[engine] ??= (async () => {
    const playwright = await load("playwright");
    const type = (playwright.default ?? playwright)[engine];
    const args = engine === "chromium" ? { args: ["--no-sandbox"] } : {};
    const tries = [{}, ...(engine === "chromium" ? [{ executablePath: "/opt/pw-browsers/chromium" }, { channel: "chrome" }] : [])];
    let fault;
    for (const more of tries) {
      try {
        const made = await type.launch({ ...args, ...more });
        launched[engine] = { ...args, ...more };
        opened.push(() => made.close());
        return made;
      } catch (error) {
        fault ??= error;
      }
    }
    if (process.env.CI !== undefined || engine !== "chromium") {
      execFileSync("npx", ["playwright", "install", ...(existsSync("/home/runner") ? ["--with-deps"] : []), engine], { cwd: APP, stdio: "ignore", env: outside() });
      const made = await type.launch(args);
      opened.push(() => made.close());
      return made;
    }
    throw new Error(`no browser: ${fault.message.split("\n")[0]}`);
  })();
  return browsers[engine];
}

/** Opens an address in a visit of its own, with its own storage and clipboard. */
export async function open(server, { visit = "/", now, stopped, width = 1280, height = 800, engine, dark, context: given } = {}) {
  const made = await browser(engine);
  const context = given ?? (await made.newContext({ viewport: { width, height }, locale: "en-GB", timezoneId: "Europe/Warsaw", colorScheme: dark ? "dark" : "light", reducedMotion: "reduce", ...((engine ?? ENGINE) !== "chromium" ? {} : { permissions: ["clipboard-read", "clipboard-write"] }) }));
  if (!given) opened.push(() => context.close());
  // Nothing comes from the internet: a request to another server is written down and refused.
  const strangers = [];
  if (!given)
    await context.route(
      (url) => /^https?:$/.test(url.protocol) && url.hostname !== "localhost",
      (route) => (strangers.push(route.request().url()), route.abort())
    );
  const page = await context.newPage();
  pages.add(page);
  page.on("close", () => pages.delete(page));
  page.setDefaultTimeout(5000);
  if (now) await page.clock.install({ time: new Date(now) });
  if (stopped) await page.clock.pauseAt(new Date(Date.parse(now) + 1000));
  const errors = [];
  page.on("pageerror", (error) => (errors.push(error.message), faults.push(error.message)));
  await page.goto(server.address + visit, { waitUntil: "load" });
  return {
    page,
    context,
    errors,
    strangers,
    clock: page.clock,
    ...server,
    text: async () => plain(await page.locator("body").innerText()),
    /** Waits until the text can be read and answers true; after 5 seconds it answers what can be read instead. */
    says: async (words) => {
      try {
        await page.waitForFunction((w) => document.body.innerText.replace(/[\s\u00a0\u202f]+/g, " ").includes(w), words, { timeout: 5000, polling: 50 });
        return true;
      } catch {
        return `the page says: ${plain(await page.locator("body").innerText()).slice(0, 500)}`;
      }
    },
    close: () => page.close(),
  };
}

/** One page of the portal, or the program text `entry`, without the frame around it. */
export async function mount({ page, entry, files, landing, env, answers, standIns: more = {}, extra, ...how }) {
  if (page && !existsSync(join(APP, page))) throw new Error(`portal/app/${page} is missing`);
  const out = await bundle(entry ?? entryOf(page), { ...standIns, ...more }, extra, page && [page.replace(/^src\//, ""), ...Object.keys(extra ?? {})]);
  const again = async (other = {}) => open(await serve(out, { files: other.files ?? files, landing: other.landing ?? landing, env: other.env ?? env }, other.answers ?? answers), { ...how, ...other });
  return Object.assign(await again(), { again });
}

/** The whole portal, as it is put online. `again` opens it with other files, answers or another address. */
export async function portal({ files = fileList(), landing, answers, env, headers, build, more, ...how } = {}) {
  const out = await built(build, more);
  const again = async (other = {}) => open(await serve(out, { files: other.files ?? files, landing: other.landing ?? landing, env: other.env ?? env }, other.answers ?? answers, other.headers ?? headers), { ...how, ...other });
  return Object.assign(await again(), { again, folder: out });
}

/** For `answers`: the server never answers, so the page stays in the state of waiting. */
export const silence = (path) => (path.startsWith("/api/") ? new Promise(() => undefined) : undefined);

/**
 * What keeps people from using a page (PORT-014): the rules of WCAG 2.2 A and AA that a script can check. With `narrow` the page must also fit into that width without sideways scrolling;
 * a wide table scrolls by itself. Nothing found: [].
 */
export async function barriers({ page }, narrow) {
  await page.locator("h1, [role=status]").first().waitFor({ state: "attached" }).catch(() => undefined);
  await page.evaluate(readFileSync(need.resolve("axe-core/axe.min.js"), "utf8"));
  const found = await page.evaluate(async (tags) => {
    const { violations } = await window.axe.run(document, { runOnly: tags });
    return [...violations.map((v) => `${v.id}: ${v.nodes.slice(0, 3).map((n) => n.html.slice(0, 90)).join(" and ")}`)];
  }, ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]);
  if (!narrow) return found;
  await page.setViewportSize({ width: narrow, height: 800 });
  const over = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  return over > 0 ? [...found, `${over} pixels are cut at a width of ${narrow}`] : found;
}

const LANDING_BUCKET = "zohelo-landing-prod";
const FOLDER = "application/vnd.google-apps.folder";
const digest = (text) => createHash("sha256").update(text).digest("hex");

/**
 * The list of files that the portal reads, made as portal/publish_index.py makes it. `shown` names the addresses of the
 * lakehouse and `landing` those of the original files; gives the files to add to the storage of the lakehouse.
 */
export function fileList(shown = {}, landing = {}) {
  const ids = {};
  const parents = {};
  const add = (id, meta, more = {}) => {
    (ids[digest(id).slice(0, 2)] ??= {})[id] = { meta, ...more };
    for (const p of meta.parents) ((parents[digest(p).slice(0, 2)] ??= {})[p] ??= []).push(meta);
  };
  const folderId = (path) => (path ? `r2f-${digest(`folder:${path}`).slice(0, 32)}` : "r2-root-zohelo-data");
  const folder = (id, name, parent) => ({ id, name, mimeType: FOLDER, parents: [parent], trashed: false, capabilities: { canDownload: false } });
  add(folderId(""), folder(folderId(""), "zohelo-data", "root"));
  const made = new Set();
  for (const [name, files] of [[LANDING_BUCKET, landing], ["zohelo-lakehouse-prod", shown]])
    for (const [key, content] of Object.entries(files)) {
      const parts = key.split("/");
      for (let i = 1; i < parts.length; i++) {
        const path = parts.slice(0, i).join("/");
        if (!made.has(path)) add(folderId(path), folder(folderId(path), parts[i - 1], folderId(parts.slice(0, i - 1).join("/"))));
        made.add(path);
      }
      const all = bytes(content);
      const id = `r2o-${digest(`${name}\n${key}`).slice(0, 40)}`;
      add(id, { id, name: parts.at(-1), mimeType: TYPES[extname(key)] ?? "application/octet-stream", size: String(all.length), modifiedTime: "2026-12-26T05:00:00Z", version: digest(all).slice(0, 32), sha256Checksum: digest(all), parents: [folderId(parts.slice(0, -1).join("/"))], trashed: false, capabilities: { canDownload: true } }, { r2: { bucket: name, key } });
    }
  const prefix = "_portal_index/v1/proof";
  const all = { "_portal_index/v1/current.json": { format_version: 1, index_prefix: prefix, source_run: digest(JSON.stringify([ids])).slice(0, 24) } };
  for (let i = 0; i < 256; i++) {
    const part = i.toString(16).padStart(2, "0");
    all[`${prefix}/ids/${part}.json`] = ids[part] ?? {};
    all[`${prefix}/parents/${part}.json`] = parents[part] ?? {};
  }
  return { ...shown, ...all };
}
