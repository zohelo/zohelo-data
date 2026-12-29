/*
Scenario check of PORT-050: every program part of the portal comes from the portal.

Written by the architect before the code. How it works after the change:

  vite.config.ts    a plugin of our own, for `build` only, puts these files into the finished portal. <v> is the version of the engine,
                    a constant of vite.config.ts that wasmConnection.ts gets through `define`:  v2.0.1  for the package installed today.
        duckdb/<v>/engine.0.wasm, engine.1.wasm    duckdb-base.wasm of the package, cut into pieces of at most 20 MB (20,000,000 bytes).
                    How many there are goes to wasmConnection.ts through `define` too. No file of the portal is larger than 25 MB.
        duckdb/<v>/wasm_eh/<name>.duckdb_extension.wasm    the extensions parquet, json and icu, fetched while building from
                    DUCK_UI_DUCKDB_EXTENSIONS_URL, or from https://extensions.duckdb.org without that setting, at <v>/wasm_eh/<name>…
                    An answer that is not 200 stops the build. DuckDB checks their signature itself, so no sum is kept.
        index.html  names the rule about servers in <meta http-equiv="Content-Security-Policy">: the constant CSP without
                    https://cdn.jsdelivr.net. `vite preview` sends the same constant as a header, as today.
  wasmConnection.ts in a build the pieces are fetched together, put into one Blob of type application/wasm, and its address goes to
                    db.instantiate; it is released afterwards. The worker stays a file of the portal. In `vite dev` the whole file is taken as today.
                    After opening, custom_extension_repository and autoinstall_extension_repository are set to the full
                    address of the folder duckdb of the portal. Nothing installs "excel" any more: nothing here reads an Excel file.
  Gone:             __DUCK_UI_BUILD_DUCKDB_CDN_ONLY__, getCdnBundles, getJsDelivrBundles and the settings DUCK_UI_DUCKDB_WASM_USE_CDN
                    and DUCK_UI_DUCKDB_WASM_BASE_URL in these two files. deploy-portal.yml may still set DUCK_UI_DUCKDB_WASM_CDN_ONLY; nothing reads it.
*/
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { Cases, once } from "../browser.mjs";
import { LANDING, entries, rows, storage, workspace } from "../lakehouse.mjs";

const PROVES = ["portal/app/src/services/duckdb/wasmConnection.ts", "portal/app/vite.config.ts"];

/** One row, 2026-12-24 and 4.26, as a Parquet file. */
const PARQUET = Buffer.from(
  "UEFSMRUAFQgVDCwVAhUAFQYVBgAABAxLUQAAFQAVEBUULBUCFQAVBhUGAAAIHArXo3A9ChFAFQIZPDUAGA1kdWNrZGJfc2NoZW1hFQQAFQIlABgDZGF5JQwAFQolABgEcmF0ZQAWAhkcGSwmABwVAhkVABkYA2RheRUCFgIWKhYuJgg8GARLUQAAGARLUQAAFgAoBEtRAAAYBEtRAAAREQAZHBUAFQAVAgAAACYAHBUKGRUAGRgEcmF0ZRUCFgIWMhY2JjY8GAgK16NwPQoRQBgICtejcD0KEUAWACgICtejcD0KEUAYCArXo3A9ChFAEREWAAAZHBUAFQAVAgAAABZcFgImCBZkACgoRHVja0RCIHZlcnNpb24gdjIuMC4xIChidWlsZCA4ZDc4MTE0ZTkwKRksHAAAHAAAAAYBAABQQVIx",
  "base64"
);
const cases = new Cases();
const lake = { landing: LANDING, files: storage({ "04_gold/fact_rates/data.parquet": PARQUET }) };
// The setting stands in every build of this check, as in deploy-portal.yml.
const first = once(() => workspace({ ...lake, build: { DUCK_UI_DUCKDB_WASM_CDN_ONLY: "true" } }));

const table = once(async () => {
  const screen = await first();
  await entries(screen, "04_gold");
  await screen.page.getByTitle(/^fact_rates · SQL/).click();
  return { screen, shown: await rows(screen) };
});
const others = (screen) => `other servers: ${new Set(screen.strangers.map((s) => new URL(s).origin)).size}`;

await cases.same("S-PORT-050-3", "https://cdn.example/x.js => refused", async () => {
  const { page, strangers } = await first();
  const before = strangers.length;
  const answers = await page.evaluate(async (addresses) => {
    const found = [];
    for (const src of addresses) {
      const refused = new Promise((done) => document.addEventListener("securitypolicyviolation", (e) => done(e.effectiveDirective.startsWith("script-src") ? "refused" : e.effectiveDirective), { once: true }));
      const other = new Promise((done) => {
        const script = Object.assign(document.createElement("script"), { src, onload: () => done("ran"), onerror: () => setTimeout(() => done("asked for"), 300) });
        document.head.append(script);
      });
      found.push(await Promise.race([refused, other]));
    }
    return found;
  }, ["https://cdn.example/x.js", "https://cdn.jsdelivr.net/npm/x.js", "/env.js"]);
  return [...answers, strangers.length - before];
}, ["refused", "refused", "ran", 0]);
await cases.same("S-PORT-050-4", "built as in deploy-portal.yml => other servers: 0", async () => {
  const { screen } = await table();
  const { folder } = await first();
  const programs = readdirSync(folder, { recursive: true }).filter((f) => /\.(js|html)$/.test(f) && !f.includes("worker"));
  return [others(screen), programs.filter((f) => /jsdelivr\.net/.test(readFileSync(join(folder, f), "utf8")) && !/monaco/i.test(f))];
}, ["other servers: 0", []]);
await cases.end();
