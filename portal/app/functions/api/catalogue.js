/**
 * GET /api/catalogue (PORT-023): the light list of everything, the file 06_published/portal/v1/catalogue.json as it is
 * (.assembly/agreed/warehouse/catalogue/light_file.py), behind the sign-in. Status 503 when it is missing or cannot be
 * read. The search (CAT-006) and "made from and used for" (CAT-007) read it.
 * @param {{ env: { LAKEHOUSE: R2Bucket } }} context @returns {Promise<Response>}
 */
export async function onRequestGet({ env }) {
  try {
    const object = await env.LAKEHOUSE.get("06_published/portal/v1/catalogue.json");
    if (!object) {
      return new Response(JSON.stringify({ error: "The list could not be read." }), {
        status: 503,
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
