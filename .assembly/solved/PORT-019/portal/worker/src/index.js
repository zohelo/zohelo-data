// The portal's read API over R2, served as a Cloudflare Pages Function under /api on the
// portal's own origin (app/functions/api/[[path]].js). The door (app/functions/_middleware.js)
// checks who asks before any request reaches it. This file only says which file answers.
import { download } from "./files/download.js";
import { addressOf, allowedOrigin, cors, json, originOf } from "./files/shared.js";
import { tree } from "./files/tree.js";

const CONTENT = new Set(["media","r2-url"]);

export default {
  async fetch(request,env) {
    const origin=originOf(request);
    if (origin && !allowedOrigin(origin)) return new Response("Origin not allowed",{status:403});
    if (request.method==="OPTIONS") return new Response(null,{status:204,headers:cors(origin)});
    if (!["GET","HEAD"].includes(request.method)) return json({error:{status:"METHOD_NOT_ALLOWED"}},405,origin);
    try {
      const url=addressOf(request);
      const content=url.pathname.startsWith("/r2/object/") || CONTENT.has(url.searchParams.get("alt")||"");
      return await (content?download(request,env):tree(request,env));
    } catch (error) {
      console.error("request failed", error);
      return json({error:{status:"INTERNAL",message:"Internal error."}},500,origin);
    }
  }
};
