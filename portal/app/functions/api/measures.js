/**
 * GET /api/measures (PORT-023): the files of the explorer as they are, behind the sign-in. Without a question it answers
 * 06_published/portal/v1/measures.json, with ?block=<name> 06_published/portal/v1/blocks/<name>.json. Status 404 when
 * the block is not there or its name has other signs than letters, digits, "_", "-", "." and ":"; 503 when the storage
 * cannot be read or measures.json is missing. The explorer reads it (EXPL-004, EXPL-005).
 * @param {{ request: Request, env: { LAKEHOUSE: R2Bucket } }} context @returns {Promise<Response>}
 */
export async function onRequestGet({ request, env }) {
  const url = new URL(request.url);
  const hasBlock = url.searchParams.has("block");
  const block = url.searchParams.get("block");
  let path = "06_published/portal/v1/measures.json";

  if (hasBlock) {
    if (!block || !/^[a-zA-Z0-9_\-\.\:]+$/.test(block)) {
      return new Response(JSON.stringify({ error: "There is no such block." }), {
        status: 404,
        headers: { "content-type": "application/json" },
      });
    }
    path = `06_published/portal/v1/blocks/${block}.json`;
  }

  try {
    const object = await env.LAKEHOUSE.get(path);
    if (!object) {
      const status = hasBlock ? 404 : 503;
      const errorMsg = hasBlock ? "There is no such block." : "The list could not be read.";
      return new Response(JSON.stringify({ error: errorMsg }), {
        status,
        headers: { "content-type": "application/json" },
      });
    }
    return new Response(object.body, {
      headers: {
        "content-type": "application/json",
        "cache-control": "no-store",
      },
    });
  } catch (error) {
    return new Response(JSON.stringify({ error: "The list could not be read." }), {
      status: 503,
      headers: { "content-type": "application/json" },
    });
  }
}
