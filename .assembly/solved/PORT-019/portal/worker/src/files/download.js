// Hands out the content of a file: directly, or by a signed link that is valid for 180 seconds.
import { addressOf, byId, cors, json, notFound, originOf, PREFIX, UNKNOWN_FILE } from "./shared.js";

const LINK_SECONDS = 180;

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
  if (expires > Math.floor(Date.now()/1000)+LINK_SECONDS) return false;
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
  const expires=Math.floor(Date.now()/1000)+LINK_SECONDS;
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
  if (!address) return notFound("No R2 object is mapped to this file.",origin);
  const bucket=address.bucket==="zohelo-landing-prod"?env.LANDING:env.LAKEHOUSE;
  const head=await bucket.head(address.key);
  if (!head) return notFound("Mapped R2 object is missing.",origin);
  const range=rangeSpec(request.headers.get("range"),head.size);
  if (range?.invalid) {
    const h=cors(origin); h.set("content-range","bytes */"+head.size);
    return new Response(null,{status:416,headers:h});
  }
  const object=range?await bucket.get(address.key,{range:{offset:range.offset,length:range.length}}):await bucket.get(address.key);
  if (!object) return notFound("Mapped R2 object is missing.",origin);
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

/** Answers a signed link: /r2/object/<id>. */
async function linked(id,url,request,env,origin) {
  const mode=url.searchParams.get("mode")==="download"?"download":"open";
  const expires=Number(url.searchParams.get("expires")||"0");
  const signature=url.searchParams.get("signature")||"";
  if (!(await verifyObjectUrl(env,id,mode,expires,signature))) {
    return json({error:{status:"PERMISSION_DENIED",message:"Download link expired or is invalid."}},403,origin);
  }
  const record=await byId(env,id);
  return record?media(request,env,record,origin,mode):notFound(UNKNOWN_FILE,origin);
}

/** Answers /drive/v3/files/<id>?alt=media, /drive/v3/files/<id>?alt=r2-url and /r2/object/<id>. */
export async function download(request,env) {
  const origin=originOf(request);
  const url=addressOf(request);
  const direct=/^\/r2\/object\/([^/]+)$/.exec(url.pathname);
  if (direct) return linked(decodeURIComponent(direct[1]),url,request,env,origin);
  const match=/^\/drive\/v3\/files\/([^/]+)$/.exec(url.pathname);
  if (!match) return notFound("",origin);
  const id=decodeURIComponent(match[1]);
  const record=await byId(env,id);
  if (!record) return notFound(UNKNOWN_FILE,origin);
  if (url.searchParams.get("alt")==="media") return media(request,env,record,origin);
  const mode=url.searchParams.get("mode")==="download"?"download":"open";
  return json({url:await issueObjectUrl(request,env,id,mode),expires_in:LINK_SECONDS},200,origin);
}
