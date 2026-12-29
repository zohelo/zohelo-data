import { readFileSync, statSync } from 'node:fs';
import { defineConfig, loadEnv, type Plugin } from 'vite';
import react from '@vitejs/plugin-react';
import path from 'path';
import pkg from './package.json';
import tailwindcss from '@tailwindcss/vite';

// The DuckDB engine the portal runs, the extensions it may load beside it, and the size of the pieces
// the engine is cut into: Cloudflare Pages takes files of 25 MB at most.
const DUCKDB_ENGINE_VERSION = 'v2.0.1';
const DUCKDB_EXTENSIONS = ['parquet', 'json', 'icu'];
const DUCKDB_EXTENSIONS_URL = 'https://extensions.duckdb.org';
const ENGINE_FILE = 'node_modules/@duckdb/duckdb-wasm/dist/duckdb-base.wasm';
const ENGINE_PIECE_BYTES = 20_000_000;

// Applied by `vite preview`. Production hosting supplies matching headers.
// Not applied to `vite dev`, whose HMR needs inline scripts.
// 'wasm-unsafe-eval' is DuckDB WASM; the engine and its extensions come from the portal itself;
// broad connect-src is the point of the app (httpfs reads, external servers,
// AI providers). No 'unsafe-inline' for scripts — env.js is a real file.
const CSP = [
  "default-src 'self'",
  "script-src 'self' blob: 'wasm-unsafe-eval'",
  "worker-src 'self' blob:",
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data: blob: https:",
  "font-src 'self' data:",
  "connect-src 'self' https: http: data: blob:",
  "frame-src 'self'",
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'self'",
].join('; ');

/** Puts the engine, cut into pieces, and the DuckDB extensions beside the portal's files, in a build. */
const duckdbFiles = (extensionsUrl: string, enginePieces: number): Plugin => ({
  name: 'duckdb-files',
  apply: 'build',
  async generateBundle() {
    const engine = readFileSync(path.resolve(__dirname, ENGINE_FILE));
    for (let index = 0; index < enginePieces; index += 1) {
      const start = index * ENGINE_PIECE_BYTES;
      this.emitFile({
        type: 'asset',
        fileName: `duckdb/${DUCKDB_ENGINE_VERSION}/engine.${index}.wasm`,
        source: engine.subarray(start, start + ENGINE_PIECE_BYTES),
      });
    }
    for (const name of DUCKDB_EXTENSIONS) {
      const response = await fetch(`${extensionsUrl}/${DUCKDB_ENGINE_VERSION}/wasm_eh/${name}.duckdb_extension.wasm`);
      if (!response.ok) {
        throw new Error(`Fetching the DuckDB extension ${name} failed: ${response.status}`);
      }
      this.emitFile({
        type: 'asset',
        fileName: `duckdb/${DUCKDB_ENGINE_VERSION}/wasm_eh/${name}.duckdb_extension.wasm`,
        source: Buffer.from(await response.arrayBuffer()),
      });
    }
  },
});

/** Writes the rule about servers into the built page, so the browser refuses any other server. */
const cspMeta = (): Plugin => ({
  name: 'csp-meta',
  apply: 'build',
  transformIndexHtml() {
    return [
      {
        tag: 'meta',
        attrs: { 'http-equiv': 'Content-Security-Policy', content: CSP },
        injectTo: 'head-prepend',
      },
    ];
  },
});

export default defineConfig(({ mode }) => {
  // Only load DUCK_UI_ prefixed env vars to prevent leaking CI secrets
  // (e.g., GITHUB_TOKEN, GHCR_PAT) into the JS bundle
  const env = loadEnv(mode, process.cwd(), 'DUCK_UI_');
  const extensionsUrl = env.DUCK_UI_DUCKDB_EXTENSIONS_URL || DUCKDB_EXTENSIONS_URL;
  const enginePieces = Math.ceil(statSync(path.resolve(__dirname, ENGINE_FILE)).size / ENGINE_PIECE_BYTES);

  // Manually construct the object to be defined
  // Filter out keys with invalid JS identifier characters (fixes Windows builds where
  // env vars like "=::" exist). See: https://github.com/caioricciuti/duck-ui/issues/26
  const processEnvValues: Record<string, string> = {};
  for (const key in env) {
    if (/^[a-zA-Z_][a-zA-Z0-9_]*$/.test(key)) {
      processEnvValues[`import.meta.env.${key}`] = JSON.stringify(env[key]);
    }
  }

  return {
    base: process.env.DUCK_UI_BASEPATH ?? './',
    plugins: [
      react(),
      tailwindcss(),
      duckdbFiles(extensionsUrl, enginePieces),
      cspMeta(),
    ],
    server: {
      headers: {
        'Cross-Origin-Opener-Policy': 'same-origin',
        'Cross-Origin-Embedder-Policy': 'credentialless',
      },
    },
    preview: {
      headers: {
        'Cross-Origin-Opener-Policy': 'same-origin',
        'Cross-Origin-Embedder-Policy': 'credentialless',
        'Content-Security-Policy': CSP,
      },
    },
    resolve: {
      alias: {
        '@': path.resolve(__dirname, './src'),
      },
    },
    define: {
      __DUCK_UI_VERSION__: JSON.stringify(pkg.version),
      __DUCK_UI_RELEASE_DATE__: JSON.stringify(pkg.release_date),
      __DUCK_UI_DUCKDB_ENGINE_VERSION__: JSON.stringify(DUCKDB_ENGINE_VERSION),
      __DUCK_UI_DUCKDB_ENGINE_PARTS__: JSON.stringify(enginePieces),
      ...processEnvValues // Spread the processed variables
    },
  };
});
