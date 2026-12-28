// Answers what is there: the folders and files of R2, the list of tables and the published layer.
import { addressOf, byId, children, cors, json, notFound, originOf, UNKNOWN_FILE } from "./shared.js";

const FOLDER = "application/vnd.google-apps.folder";  // folder type the app's file browser expects
// The internal table catalog, written by gold.publish (warehouse/publish.py tables_json) after each weekly build.
const CATALOG_CURRENT = "06_published/v1/review/tables.json";
// The published layer (docs/published.md), served read-only after sign-in at /api/published/v1/<path>.
const PUBLISHED_PREFIX = "06_published/v1/";
// review/topics.json is the internal topics review copy while topics.publish is false (docs/topics.md, "Internal review").
const PUBLISHED_PATH = /^(catalog\/catalog\.json|catalog\/[a-z_]+\.parquet|manifest\.json|status\.json|kpi\/[a-z0-9_]+\/(latest\.json|series\.parquet)|geo\/[a-z0-9]+\.geojson|feed\/(changes\.json|calendar\.ics)|review\/topics\.json)$/;

function unescapeQuery(value) {
  return value.replace(/\\'/g,"'").replace(/\\\\/g,"\\");
}

async function listFiles(url,env) {
  const q=url.searchParams.get("q")||"";
  const parentIds=[...q.matchAll(/'((?:\\.|[^'\\])+)' in parents/g)].map(m=>unescapeQuery(m[1]));
  if (!parentIds.length) return {files:[],incompleteSearch:false};
  const nameMatch=q.match(/name='((?:\\.|[^'\\])*)'/);
  const wantedName=nameMatch?unescapeQuery(nameMatch[1]):null;
  const wantsFolder=/mimeType\s*=\s*'application\/vnd\.google-apps\.folder'/.test(q);
  const excludesFolder=/mimeType\s*!=\s*'application\/vnd\.google-apps\.folder'/.test(q);
  const seen=new Set();
  const rows=[];
  for (const parentId of parentIds) {
    for (const meta of await children(env,parentId)) {
      if (!meta || seen.has(meta.id)) continue;
      seen.add(meta.id);
      if (wantedName!==null && meta.name!==wantedName) continue;
      if (wantsFolder && meta.mimeType!==FOLDER) continue;
      if (excludesFolder && meta.mimeType===FOLDER) continue;
      rows.push(meta);
    }
  }
  rows.sort((a,b)=>String(a.name).localeCompare(String(b.name))||String(a.id).localeCompare(String(b.id)));
  const pageSize=Math.min(Math.max(Number(url.searchParams.get("pageSize")||"1000"),1),1000);
  const offset=Math.max(Number(url.searchParams.get("pageToken")||"0"),0);
  const page=rows.slice(offset,offset+pageSize);
  const next=offset+pageSize<rows.length?String(offset+pageSize):undefined;
  return {files:page,nextPageToken:next,incompleteSearch:false};
}

async function published(path,request,env,origin) {
  const object=PUBLISHED_PATH.test(path)?await env.LAKEHOUSE.get(PUBLISHED_PREFIX+path):null;
  if (!object) return notFound("No published file at this path.",origin);
  const h=cors(origin);
  object.writeHttpMetadata(h);
  h.set("etag",object.httpEtag);
  h.set("cache-control","no-store");
  return new Response(request.method==="HEAD"?null:object.body,{status:200,headers:h});
}

/** Answers /drive/v3/files, /drive/v3/files/<id> without alt, /drive/v3/catalog and /published/v1/<path>. */
export async function tree(request,env) {
  const origin=originOf(request);
  const url=addressOf(request);
  if (url.pathname==="/drive/v3/files") return json(await listFiles(url,env),200,origin);
  if (url.pathname==="/drive/v3/catalog") {
    const catalog=await env.LAKEHOUSE.get(CATALOG_CURRENT);
    if (!catalog) return notFound("The data catalog has not been published yet.",origin);
    return json(await catalog.json(),200,origin);
  }
  if (url.pathname.startsWith("/published/v1/")) return published(url.pathname.slice("/published/v1/".length),request,env,origin);
  const match=/^\/drive\/v3\/files\/([^/]+)$/.exec(url.pathname);
  if (!match) return notFound("",origin);
  const record=await byId(env,decodeURIComponent(match[1]));
  return record?json(record.meta,200,origin):notFound(UNKNOWN_FILE,origin);
}
