// The portal's read API over R2, served as a Cloudflare Pages Function under /api on the
// portal's own origin (app/functions/api/[[path]].js). Cloudflare Access signs users in before
// any request reaches it; authorize() still checks the signed-in email against the allowed list.
const FOLDER = "application/vnd.google-apps.folder";  // folder type the app's file browser expects
const INDEX_CURRENT = "_portal_index/v1/current.json";
// The internal table catalog, written by gold.publish (warehouse/publish.py tables_json) after each weekly build.
const CATALOG_CURRENT = "06_published/v1/review/tables.json";
// Read only until the first gold.publish has written CATALOG_CURRENT; removed with its writer (#1130).
const CATALOG_PREVIOUS = "_portal_catalog/v1/catalog.json";
const PREFIX = "/api";
// The published layer (docs/published.md), served read-only after sign-in at /api/published/v1/<path>.
const PUBLISHED_PREFIX = "06_published/v1/";
// review/topics.json is the internal topics review copy while topics.publish is false (docs/topics.md, "Internal review").
const PUBLISHED_PATH = /^(catalog\/catalog\.json|catalog\/[a-z_]+\.parquet|manifest\.json|status\.json|kpi\/[a-z0-9_]+\/(latest\.json|series\.parquet)|geo\/[a-z0-9]+\.geojson|feed\/(changes\.json|calendar\.ics)|review\/topics\.json)$/;
const DEV_ORIGINS = new Set(["http://localhost:5173", "http://127.0.0.1:5173"]);

let currentCache = null;
const shardCache = new Map();

function allowedOrigin(origin) {
  if (DEV_ORIGINS.has(origin)) return true;
  try {
    const host=new URL(origin).hostname;
    return host==="data.zohelo.com" || host==="zohelo-data.pages.dev" || host.endsWith(".zohelo-data.pages.dev");
  } catch {
    return false;
  }
}
function cors(origin) {
  const h = new Headers({
    "access-control-allow-headers": "Authorization, Content-Type, Range",
    "access-control-allow-methods": "GET, HEAD, OPTIONS",
    "access-control-expose-headers": "Content-Length, Content-Range, ETag, Accept-Ranges",
    "vary": "Origin",
  });
  if (origin && allowedOrigin(origin)) h.set("access-control-allow-origin", origin);
  return h;
}
function json(value, status, origin) {
  const h = cors(origin);
  h.set("content-type", "application/json; charset=utf-8");
  h.set("cache-control", "no-store");
  return new Response(JSON.stringify(value), { status, headers: h });
}
// The signed-in email: from Access's identity header when present, otherwise from the Access
// token (Cf-Access-Jwt-Assertion header or CF_Authorization cookie), verified against the
// team's public keys (env ACCESS_TEAM_DOMAIN, e.g. zohelo.cloudflareaccess.com).
let accessKeys=null;
function b64urlJson(part) {
  return JSON.parse(new TextDecoder().decode(fromBase64Url(part)));
}
async function accessEmail(request, env) {
  // Returns {email, why}: why says what was missing when there is no email (shown on 401).
  const direct=(request.headers.get("cf-access-authenticated-user-email")||"").trim().toLowerCase();
  if (direct) return {email:direct, why:"identity header"};
  const cookie=/(?:^|;\s*)CF_Authorization=([^;]+)/.exec(request.headers.get("cookie")||"");
  const fromHeader=request.headers.get("cf-access-jwt-assertion")||"";
  const token=fromHeader||(cookie?cookie[1]:"");
  const team=(env.ACCESS_TEAM_DOMAIN||"").trim();
  const seen="identity header: no; token header: "+(fromHeader?"yes":"no")+"; cookie: "+(cookie?"yes":"no")+"; team domain: "+(team||"not set");
  if (!token) return {email:"", why:"no Access token ("+seen+")"};
  if (!team) return {email:"", why:"team domain not configured ("+seen+")"};
  try {
    const parts=token.split(".");
    if (parts.length!==3) return {email:"", why:"malformed token ("+seen+")"};
    const header=b64urlJson(parts[0]);
    const payload=b64urlJson(parts[1]);
    if (!accessKeys || accessKeys.expires<Date.now()) {
      const r=await fetch("https://"+team+"/cdn-cgi/access/certs");
      if (!r.ok) return {email:"", why:"cannot read Access keys: HTTP "+r.status};
      accessKeys={expires:Date.now()+3600000,keys:(await r.json()).keys||[]};
    }
    const jwk=accessKeys.keys.find(k=>k.kid===header.kid);
    if (!jwk) return {email:"", why:"unknown token key "+header.kid};
    const key=await crypto.subtle.importKey("jwk",{kty:jwk.kty,n:jwk.n,e:jwk.e,alg:"RS256",ext:true},{name:"RSASSA-PKCS1-v1_5",hash:"SHA-256"},false,["verify"]);
    const valid=await crypto.subtle.verify("RSASSA-PKCS1-v1_5",key,fromBase64Url(parts[2]),new TextEncoder().encode(parts[0]+"."+parts[1]));
    if (!valid) return {email:"", why:"token signature invalid"};
    if (!payload.exp || payload.exp*1000<Date.now()) return {email:"", why:"token expired"};
    if (payload.iss && payload.iss!=="https://"+team) return {email:"", why:"token issuer "+payload.iss+" is not https://"+team};
    const email=typeof payload.email==="string"?payload.email.toLowerCase():"";
    return {email, why:email?"token":"token has no email"};
  } catch (error) {
    console.error("token check failed", error);
    return {email:"", why:"token check failed"};
  }
}
async function authorize(request, env) {
  const {email, why}=await accessEmail(request, env);
  if (!email) return { ok:false, status:401, message:"Sign in required: "+why+"." };
  const allowed=(env.PORTAL_SIGNIN_ALLOWED_EMAILS||"").split(",").map(e=>e.trim().toLowerCase()).filter(Boolean);
  return allowed.includes(email)
    ? { ok:true, status:200, message:"ok" }
    : { ok:false, status:403, message:"This account ("+email+") is not authorized for the Zohelo data portal." };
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
async function byId(env,id) {
  const data=await shard(env,"ids",id);
  return data[id]||null;
}
async function children(env,parentId) {
  const data=await shard(env,"parents",parentId);
  return Array.isArray(data[parentId])?data[parentId]:[];
}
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
function base64Url(bytes) {
  let binary="";
  for (const byte of bytes) binary+=String.fromCharCode(byte);
  return btoa(binary).replace(/\+/g,"-").replace(/\//g,"_").replace(/=+$/,"");
}
function fromBase64Url(value) {
  const base64=value.replace(/-/g,"+").replace(/_/g,"/")+"===".slice((value.length+3)%4);
  const binary=atob(base64);
  return Uint8Array.from(binary, c=>c.charCodeAt(0));
}
async function signingKey(env,usage) {
  const secret=(env.DOWNLOAD_SIGNING_KEY||"").trim();
  if (!secret) throw new Error("Download signing key is not configured.");
  return crypto.subtle.importKey(
    "raw",
    new TextEncoder().encode(secret),
    {name:"HMAC",hash:"SHA-256"},
    false,
    usage
  );
}
function signedPayload(id,mode,expires) {
  return new TextEncoder().encode(id+"\n"+mode+"\n"+expires);
}
async function signObjectUrl(env,id,mode,expires) {
  const key=await signingKey(env,["sign"]);
  const signature=await crypto.subtle.sign("HMAC",key,signedPayload(id,mode,expires));
  return base64Url(new Uint8Array(signature));
}
async function verifyObjectUrl(env,id,mode,expires,signature) {
  if (!signature || !Number.isSafeInteger(expires) || expires < Math.floor(Date.now()/1000)) return false;
  if (expires > Math.floor(Date.now()/1000)+600) return false;
  const key=await signingKey(env,["verify"]);
  try {
    return await crypto.subtle.verify(
      "HMAC",
      key,
      fromBase64Url(signature),
      signedPayload(id,mode,expires)
    );
  } catch {
    return false;
  }
}
async function issueObjectUrl(request,env,id,mode) {
  const expires=Math.floor(Date.now()/1000)+180;
  const signature=await signObjectUrl(env,id,mode,expires);
  const url=new URL(request.url);
  url.pathname=PREFIX+"/r2/object/"+encodeURIComponent(id);
  url.search="";
  url.searchParams.set("mode",mode);
  url.searchParams.set("expires",String(expires));
  url.searchParams.set("signature",signature);
  return url.toString();
}
async function resolveAddress(env,record) {
  if (!record) return null;
  if (record.r2) return record.r2;
  if (record.alias_target_id) return (await byId(env,record.alias_target_id))?.r2||null;
  return null;
}
function rangeSpec(header,size) {
  if (!header) return null;
  const m=/^bytes=(\d*)-(\d*)$/.exec(header.trim());
  if (!m) return {invalid:true};
  if (m[1]) {
    const start=Number(m[1]), end=m[2]?Number(m[2]):size-1;
    if (!Number.isSafeInteger(start)||!Number.isSafeInteger(end)||start<0||end<start||start>=size) return {invalid:true};
    const last=Math.min(end,size-1);
    return {offset:start,length:last-start+1};
  }
  const suffix=Number(m[2]);
  if (!Number.isSafeInteger(suffix)||suffix<=0) return {invalid:true};
  const length=Math.min(suffix,size);
  return {offset:size-length,length};
}
async function media(request,env,record,origin,mode="open") {
  const address=await resolveAddress(env,record);
  if (!address) return json({error:{status:"NOT_FOUND",message:"No R2 object is mapped to this file."}},404,origin);
  const bucket=address.bucket==="zohelo-landing-prod"?env.LANDING:env.LAKEHOUSE;
  const head=await bucket.head(address.key);
  if (!head) return json({error:{status:"NOT_FOUND",message:"Mapped R2 object is missing."}},404,origin);
  const range=rangeSpec(request.headers.get("range"),head.size);
  if (range?.invalid) {
    const h=cors(origin); h.set("content-range","bytes */"+head.size);
    return new Response(null,{status:416,headers:h});
  }
  const object=range?await bucket.get(address.key,{range:{offset:range.offset,length:range.length}}):await bucket.get(address.key);
  if (!object) return json({error:{status:"NOT_FOUND",message:"Mapped R2 object is missing."}},404,origin);
  const h=cors(origin);
  object.writeHttpMetadata(h);
  h.set("etag",object.httpEtag);
  h.set("accept-ranges","bytes");
  const filename=record?.meta?.name || "download";
  h.set("content-disposition",(mode==="download"?"attachment":"inline")+"; filename*=UTF-8''"+encodeURIComponent(filename));
  h.set("referrer-policy","no-referrer");
  if (range) {
    h.set("content-length",String(range.length));
    h.set("content-range","bytes "+range.offset+"-"+(range.offset+range.length-1)+"/"+head.size);
  } else h.set("content-length",String(head.size));
  return new Response(request.method==="HEAD"?null:object.body,{status:range?206:200,headers:h});
}
export default {
  async fetch(request,env) {
    const origin=request.headers.get("origin")||"";
    if (origin && !allowedOrigin(origin)) return new Response("Origin not allowed",{status:403});
    if (request.method==="OPTIONS") return new Response(null,{status:204,headers:cors(origin)});
    if (!["GET","HEAD"].includes(request.method)) return json({error:{status:"METHOD_NOT_ALLOWED"}},405,origin);
    const unsignedUrl=new URL(request.url);
    if (unsignedUrl.pathname.startsWith(PREFIX+"/")) unsignedUrl.pathname=unsignedUrl.pathname.slice(PREFIX.length);
    const direct=/^\/r2\/object\/([^/]+)$/.exec(unsignedUrl.pathname);
    if (direct) {
      const id=decodeURIComponent(direct[1]);
      const mode=unsignedUrl.searchParams.get("mode")==="download"?"download":"open";
      const expires=Number(unsignedUrl.searchParams.get("expires")||"0");
      const signature=unsignedUrl.searchParams.get("signature")||"";
      if (!(await verifyObjectUrl(env,id,mode,expires,signature))) {
        return json({error:{status:"PERMISSION_DENIED",message:"Download link expired or is invalid."}},403,origin);
      }
      const record=await byId(env,id);
      if (!record) return json({error:{status:"NOT_FOUND",message:"File ID is not present in the R2 migration index."}},404,origin);
      return media(request,env,record,origin,mode);
    }
    if (unsignedUrl.pathname==="/health") {
      // Diagnostic, no data: what the API sees of the caller's sign-in.
      const who=await accessEmail(request,env);
      return json({ok:true,storage:"cloudflare-r2",build:"access-jwt-v2",signed_in_as:who.email||null,how:who.why},200,origin);
    }
    const auth=await authorize(request,env);
    if (!auth.ok) return json({error:{status:auth.status===401?"UNAUTHENTICATED":"PERMISSION_DENIED",message:auth.message}},auth.status,origin);
    try {
      const url=unsignedUrl;
      if (url.pathname==="/health") return json({ok:true,storage:"cloudflare-r2"},200,origin);
      if (url.pathname==="/drive/v3/files") return json(await listFiles(url,env),200,origin);
      if (url.pathname==="/drive/v3/catalog") {
        const catalog=(await env.LAKEHOUSE.get(CATALOG_CURRENT))||(await env.LAKEHOUSE.get(CATALOG_PREVIOUS));
        if (!catalog) return json({error:{status:"NOT_FOUND",message:"The data catalog has not been published yet."}},404,origin);
        return json(await catalog.json(),200,origin);
      }
      if (url.pathname.startsWith("/published/v1/")) {
        const path=url.pathname.slice("/published/v1/".length);
        const object=PUBLISHED_PATH.test(path)?await env.LAKEHOUSE.get(PUBLISHED_PREFIX+path):null;
        if (!object) return json({error:{status:"NOT_FOUND",message:"No published file at this path."}},404,origin);
        const h=cors(origin);
        object.writeHttpMetadata(h);
        h.set("etag",object.httpEtag);
        h.set("cache-control","no-store");
        return new Response(request.method==="HEAD"?null:object.body,{status:200,headers:h});
      }
      const match=/^\/drive\/v3\/files\/([^/]+)$/.exec(url.pathname);
      if (!match) return json({error:{status:"NOT_FOUND"}},404,origin);
      const id=decodeURIComponent(match[1]);
      const record=await byId(env,id);
      if (!record) return json({error:{status:"NOT_FOUND",message:"File ID is not present in the R2 migration index."}},404,origin);
      if (url.searchParams.get("alt")==="media") return media(request,env,record,origin);
      if (url.searchParams.get("alt")==="r2-url") {
        const mode=url.searchParams.get("mode")==="download"?"download":"open";
        return json({url:await issueObjectUrl(request,env,id,mode),expires_in:180},200,origin);
      }
      return json(record.meta,200,origin);
    } catch (error) {
      console.error("request failed", error);
      return json({error:{status:"INTERNAL",message:"Internal error."}},500,origin);
    }
  }
};
