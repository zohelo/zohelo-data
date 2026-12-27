/*
Scenario check of PORT-019: the server of the portal is divided, its answers stay.

Written by the architect before the code. The door (portal/app/functions/_middleware.js) checks who asks, before any request
comes here. So the server reads no header about a person and has no list of accounts any more.

  portal/worker/src/index.js            fetch(request, env): the origins, OPTIONS, the methods, and which file answers. It passes
                                        on; nothing is read from the storage here.
  portal/worker/src/files/tree.js       export async function tree(request, env)      /drive/v3/files, /drive/v3/files/<id>
                                        without alt, /drive/v3/catalog, /published/v1/<path>
  portal/worker/src/files/download.js   export async function download(request, env)  /drive/v3/files/<id>?alt=media and
                                        ?alt=r2-url, /r2/object/<id>. A link is valid for 180 seconds.
  portal/worker/src/files/shared.js     what both need: the list of files, json(), the headers
  None has more than 250 lines. All get the request as it came, with /api in front.

/health goes: portal/app/functions/api/health.js answers /api/health since PORT-003, and who asks is known to the door only.
The old address _portal_catalog of the list of tables is not tried any more. Every other answer stays: status, headers and content.
*/
import { existsSync, readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { ask, Cases, environment, fileList, ROOT } from "../../../app/proof/browser.mjs";

const PROVES = ["portal/worker/src/index.js", "portal/worker/src/files/*"];

const LAKE = { "04_gold/dim_area/data.csv": "area,name\nPL,Poland\n", "06_published/v1/status.json": '{"state":"good"}', "06_published/v1/review/tables.json": '{"tables":["dim_area"]}' };
const LANDING = { "01_landing/nbp/rates.csv": "day,rate\n2026-12-24,4.26\n" };
const storage = { files: fileList(LAKE, LANDING), landing: LANDING };
const NOON = Date.parse("2026-12-27T12:00:00Z");
let now = NOON;
Date.now = () => now;

/** As behind the door: without a header that claims a name. */
const get = (path, init = {}, from = storage, asked = []) => ask(path, from, { ...init, headers: { "cf-access-authenticated-user-email": "", ...init.headers } }, asked);
const KEEP = ["content-type", "cache-control", "content-length", "content-range", "accept-ranges", "content-disposition", "referrer-policy", "etag", "access-control-allow-origin"];
const answer = async (...request) => {
  const got = await get(...request);
  const text = await got.text();
  return [got.status, KEEP.filter((h) => got.headers.has(h)).map((h) => `${h}: ${got.headers.get(h)}`).join("; "), text.startsWith("{") ? JSON.parse(text) : text];
};
const JSON_HEAD = "content-type: application/json; charset=utf-8; cache-control: no-store";
const folder = (path) => `/api/drive/v3/files?q=${encodeURIComponent(path)}`;
const CSV = "r2o-a6e6d4c9d2976e61515cdb65610ff3f844e3c31b";
const NBP = "r2f-ce9c8a4352de428eee289e5eabf406e7";
const ROOT_FOLDER = "r2-root-zohelo-data";
const SUM = "df1321ddf5466104d8a6023a5faf0214255d763407a562e6a277c1e2ec71d0af";
/** What the list of files says about the file and about a folder. */
const META = { id: CSV, name: "rates.csv", mimeType: "text/csv; charset=utf-8", size: "25", modifiedTime: "2026-12-26T05:00:00Z", version: SUM.slice(0, 32), sha256Checksum: SUM, parents: [NBP], trashed: false, capabilities: { canDownload: true } };
const dir = (id, name, parent) => ({ id, name, mimeType: "application/vnd.google-apps.folder", parents: [parent], trashed: false, capabilities: { canDownload: false } });
const LANDING_FOLDER = dir("r2f-e6effc0bdaa73eb68f9fa8c7db5e97bc", "01_landing", ROOT_FOLDER);
const GOLD_FOLDER = dir("r2f-95514b2de521795f0cd0f3b1bc35ecfe", "04_gold", ROOT_FOLDER);
const FILE = `/api/drive/v3/files/${CSV}`;
const file = (size, how = "inline", range = "") => `content-type: text/csv; charset=utf-8; content-length: ${size}; ${range}accept-ranges: bytes; content-disposition: ${how}; filename*=UTF-8''rates.csv; referrer-policy: no-referrer; etag: "b2381c46a98d0f5a184aac2ee2f01c2a"`;
const none = (message) => [404, JSON_HEAD, { error: { status: "NOT_FOUND", ...(message && { message }) } }];
const REFUSED = [403, JSON_HEAD, { error: { status: "PERMISSION_DENIED", message: "Download link expired or is invalid." } }];
const ROWS = LANDING["01_landing/nbp/rates.csv"];
const link = async (mode) => {
  const { url } = await (await get(`/api/drive/v3/files/${CSV}?alt=r2-url&mode=${mode}`)).json();
  return new URL(url);
};
const path = (url) => url.pathname + url.search;

const cases = new Cases();
const BEFORE = {};
const found = {};
const address = async (words, run, expected) => {
  BEFORE[words] = expected;
  try {
    found[words] = await run();
  } catch (error) {
    found[words] = `broke: ${error.message}`;
  }
};
const all = (...runs) => Promise.all(runs);
await address("/api/drive/v3/files", () => all(answer(folder(`'${NBP}' in parents and trashed=false`)), answer(`${folder(`'${ROOT_FOLDER}' in parents and mimeType='${LANDING_FOLDER.mimeType}'`)}&pageSize=2`), answer(folder(`'${ROOT_FOLDER}' in parents and name='04_gold'`)), answer(folder(`'${ROOT_FOLDER}' in parents and mimeType!='${LANDING_FOLDER.mimeType}'`)), answer(folder(""))), [
  [200, JSON_HEAD, { files: [META], incompleteSearch: false }],
  [200, JSON_HEAD, { files: [LANDING_FOLDER, GOLD_FOLDER], nextPageToken: "2", incompleteSearch: false }],
  [200, JSON_HEAD, { files: [GOLD_FOLDER], incompleteSearch: false }],
  [200, JSON_HEAD, { files: [], incompleteSearch: false }],
  [200, JSON_HEAD, { files: [], incompleteSearch: false }],
]);
await address("/api/drive/v3/files/<id>", () => all(answer(FILE), answer("/api/drive/v3/files/none")), [[200, JSON_HEAD, META], none("File ID is not present in the R2 migration index.")]);
await address("/api/drive/v3/files/<id>?alt=media", () => all(answer(`${FILE}?alt=media`), answer(`${FILE}?alt=media`, { headers: { range: "bytes=4-7" } }), answer(`${FILE}?alt=media`, { headers: { range: "bytes=-5" } }), answer(`${FILE}?alt=media`, { headers: { range: "bytes=900-" } }), answer(`${FILE}?alt=media`, { method: "HEAD" }), answer(`/api/drive/v3/files/${NBP}?alt=media`)), [
  [200, file(25), ROWS],
  [206, file(4, "inline", "content-range: bytes 4-7/25; "), "rate"],
  [206, file(5, "inline", "content-range: bytes 20-24/25; "), "4.26\n"],
  [416, "content-range: bytes */25", ""],
  [200, file(25), ""],
  none("No R2 object is mapped to this file."),
]);
await address("/api/drive/v3/files/<id>?alt=r2-url", () => answer(`${FILE}?alt=r2-url&mode=download`), [200, JSON_HEAD, { url: `https://data.zohelo.com/api/r2/object/${CSV}?mode=download&expires=1798372980&signature=5rE6oCs6T5zE3KGN-BvV7uf6IbKDbire-y6od2vGxyc`, expires_in: 180 }]);
await address("/api/r2/object/<id>", async () => {
  const [save, show] = [await link("download"), await link("open")];
  const swapped = new URL(show);
  swapped.searchParams.set("mode", "download");
  return all(answer(path(save)), answer(path(show)), answer(path(swapped)), answer(`/api/r2/object/${CSV}`));
}, [[200, file(25, "attachment"), ROWS], [200, file(25), ROWS], REFUSED, REFUSED]);
await address("/api/drive/v3/catalog", () => all(answer("/api/drive/v3/catalog"), answer("/api/drive/v3/catalog", { headers: { origin: "https://x.zohelo-data.pages.dev" } }), answer("/api/drive/v3/catalog", { headers: { origin: "https://evil.example" } })), [
  [200, JSON_HEAD, { tables: ["dim_area"] }],
  [200, `${JSON_HEAD}; access-control-allow-origin: https://x.zohelo-data.pages.dev`, { tables: ["dim_area"] }],
  [403, "content-type: text/plain;charset=UTF-8", "Origin not allowed"],
]);
await address("/api/published/v1/<path>", () => all(answer("/api/published/v1/status.json"), answer("/api/published/v1/manifest.json"), answer("/api/published/v1/review/tables.json")), [
  [200, 'content-type: application/json; cache-control: no-store; etag: "77e100c14dea6bd21642b90a08ac2bb3"', { state: "good" }],
  none("No published file at this path."),
  none("No published file at this path."),
]);
await address("/api/<anything else>", () => answer("/api/nothing"), none());
await address("/api/drive/v3/files by another method", () => all(answer(FILE, { method: "POST" }), answer(FILE, { method: "OPTIONS" })), [[405, JSON_HEAD, { error: { status: "METHOD_NOT_ALLOWED" } }], [204, "", ""]]);
const other = Object.keys(BEFORE).filter((words) => JSON.stringify(found[words]) !== JSON.stringify(BEFORE[words]));
await cases.same("S-PORT-019-1", "9 addresses => 0 differences", [`${Object.keys(BEFORE).length} addresses, ${other.length} differences`, ...other.map((words) => ({ [words]: found[words] }))], ["9 addresses, 0 differences"]);
await cases.same("S-PORT-019-1", "the storage or the key is missing: 500 without a reason", async () => all(answer(FILE, {}, { files: {} }), answer(`${FILE}?alt=r2-url`, {}, { ...storage, env: { DOWNLOAD_SIGNING_KEY: "" } })), Array(2).fill([500, JSON_HEAD, { error: { status: "INTERNAL", message: "Internal error." } }]));

const SERVER = join(ROOT, "portal/worker/src");
const files = readdirSync(SERVER, { recursive: true }).filter((f) => f.endsWith(".js") && !f.startsWith("access"));
const text = (f) => (existsSync(join(SERVER, f)) ? readFileSync(join(SERVER, f), "utf8") : undefined);
await cases.same("S-PORT-019-2", "search => 0 matches outside access", () => `${files.flatMap((f) => text(f).match(/cf-access-|CF_Authorization|ALLOWED_EMAILS|ACCESS_TEAM_DOMAIN/gi) ?? []).length} matches outside access`, "0 matches outside access");
await cases.same("S-PORT-019-2", "a claimed name changes nothing", async () => all(...["owner@example.com", "stranger@example.com", ""].map(async (name) => (await get(FILE, { headers: { "cf-access-authenticated-user-email": name } })).status)), [200, 200, 200]);
await cases.same("S-PORT-019-2", "one small file for each kind of address", () => ["index.js", "files/tree.js", "files/download.js", "files/shared.js"].filter((f) => !(text(f)?.trimEnd().split("\n").length <= 250)), []);
await cases.same("S-PORT-019-3", "tables.json missing => 404, 1 read", async () => {
  const asked = [];
  const { "06_published/v1/review/tables.json": gone, ...rest } = storage.files;
  const { status } = await get("/api/drive/v3/catalog", {}, { ...storage, files: { ...rest, "_portal_catalog/v1/catalog.json": gone } }, asked);
  return `${status}, ${asked.length} read`;
}, "404, 1 read");
const after = async (seconds, take) => {
  now = NOON;
  const url = await link("open");
  now = NOON + seconds * 1000;
  try {
    const { status } = await take(url);
    return status === 403 ? "refused" : status;
  } finally {
    now = NOON;
  }
};
await cases.same("S-PORT-019-4", "181 seconds => refused", async () => [await after(181, (url) => get(path(url))), await after(180, (url) => get(path(url)))], ["refused", 200]);
await cases.same("S-PORT-019-4", "by download.js itself, and no link that claims a later end", async () => {
  const { download } = await import(`${join(SERVER, "files/download.js")}`);
  const env = environment(storage);
  const late = (url) => (url.searchParams.set("expires", String(Number(url.searchParams.get("expires")) + 60)), url);
  return [await after(181, (url) => download(new Request(url), env)), await after(10, (url) => download(new Request(url), env)), await after(10, (url) => download(new Request(late(url)), env))];
}, ["refused", 200, "refused"]);
await cases.end();
