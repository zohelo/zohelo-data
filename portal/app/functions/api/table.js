/** The page of one table: its entry and its columns, from the published catalogue (PORT-018). */

const FILE = "06_published/portal/v1/catalogue.json";

/** The full name of a table: a name without its layer means gold. */
function fullName(name) {
  return name.includes(".") ? name : `gold.${name}`;
}

/** The catalogue as an object, or null when it is missing or is not JSON. */
async function readCatalogue(env) {
  try {
    const object = await env.LAKEHOUSE.get(FILE);
    if (!object) {
      return null;
    }
    return await object.json();
  } catch (fault) {
    if (fault instanceof SyntaxError) {
      return null;
    }
    throw fault;
  }
}

/** A JSON answer with its status. */
function reply(status, body) {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

export async function onRequestGet({ request, env }) {
  const name = fullName(new URL(request.url).searchParams.get("name") ?? "");
  const catalogue = await readCatalogue(env);
  if (catalogue === null) {
    return reply(503, { error: "The catalogue cannot be read." });
  }
  const entry = catalogue.entries.find((item) => item.kind === "table" && item.name === name);
  if (!entry) {
    return reply(404, { name });
  }
  const columns = catalogue.entries.filter((item) => item.kind === "column" && item.table === name);
  return reply(200, { entry, columns });
}
