// What the files of the portal's server share: which origins may ask, the headers, and the list of files in R2.
const INDEX_CURRENT = "_portal_index/v1/current.json";
export const PREFIX = "/api";
const DEV_ORIGINS = new Set(["http://localhost:5173", "http://127.0.0.1:5173"]);

let currentCache = null;
const shardCache = new Map();

export function allowedOrigin(origin) {
  if (DEV_ORIGINS.has(origin)) return true;
  try {
    const host=new URL(origin).hostname;
    return host==="data.zohelo.com" || host==="zohelo-data.pages.dev" || host.endsWith(".zohelo-data.pages.dev");
  } catch {
    return false;
  }
}

export function cors(origin) {
  const h = new Headers({
    "access-control-allow-headers": "Authorization, Content-Type, Range",
    "access-control-allow-methods": "GET, HEAD, OPTIONS",
    "access-control-expose-headers": "Content-Length, Content-Range, ETag, Accept-Ranges",
    "vary": "Origin",
  });
  if (origin && allowedOrigin(origin)) h.set("access-control-allow-origin", origin);
  return h;
}

export function json(value, status, origin) {
  const h = cors(origin);
  h.set("content-type", "application/json; charset=utf-8");
  h.set("cache-control", "no-store");
  return new Response(JSON.stringify(value), { status, headers: h });
}

async function shardName(value) {
  const d=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(value));
  return [...new Uint8Array(d).slice(0,1)].map(x=>x.toString(16).padStart(2,"0")).join("");
}

async function current(env) {
  if (currentCache && currentCache.expires>Date.now()) return currentCache.value;
  const o=await env.LAKEHOUSE.get(INDEX_CURRENT);
  if (!o) throw new Error("R2 portal index pointer is missing.");
  const value=await o.json();
  if (!value || value.format_version!==1 || typeof value.index_prefix!=="string") throw new Error("R2 portal index pointer is invalid.");
  currentCache={expires:Date.now()+60000,value};
  return value;
}

async function shard(env,kind,id) {
  const cfg=await current(env);
  const part=await shardName(id);
  const cacheKey=kind+":"+part+":"+cfg.source_run;
  if (shardCache.has(cacheKey)) return shardCache.get(cacheKey);
  const o=await env.LAKEHOUSE.get(cfg.index_prefix+"/"+kind+"/"+part+".json");
  if (!o) throw new Error("R2 portal index shard is missing.");
  const value=await o.json();
  shardCache.set(cacheKey,value);
  if (shardCache.size>48) shardCache.delete(shardCache.keys().next().value);
  return value;
}

export async function byId(env,id) {
  const data=await shard(env,"ids",id);
  return data[id]||null;
}

export async function children(env,parentId) {
  const data=await shard(env,"parents",parentId);
  return Array.isArray(data[parentId])?data[parentId]:[];
}

/** The address as asked, without /api in front. */
export function addressOf(request) {
  const url=new URL(request.url);
  if (url.pathname.startsWith(PREFIX+"/")) url.pathname=url.pathname.slice(PREFIX.length);
  return url;
}

/** The origin that asked, or nothing. */
export function originOf(request) {
  return request.headers.get("origin")||"";
}

/** 404 with a reason. */
export function notFound(message,origin) {
  return json({error:{status:"NOT_FOUND",...(message&&{message})}},404,origin);
}

export const UNKNOWN_FILE = "File ID is not present in the R2 migration index.";
