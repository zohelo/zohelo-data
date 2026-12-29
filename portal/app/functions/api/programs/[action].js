/**
 * The programs' address for the list of measures (PUBL-011): search. Nothing else has an address here yet.
 *
 *   GET /api/programs/search?q=bezrobocie                       {"measures": [...]}, see search.js
 *
 * Every other name is 404 {"error": "There is no such address."}.
 * All answers are JSON with "cache-control: no-store". The door (functions/_middleware.js) has checked the key before.
 */

import { measures, search } from "../../../../worker/src/programs/search.js";

/**
 * One answer without the frame of the web, also for the way in for AI assistants.
 * @param {string} action @param {URLSearchParams} params @param {object} env
 * @returns {Promise<{status: number, body: object}>}
 */
export async function answer(action, params, env) {
  if (action !== "search") return { status: 404, body: { error: "There is no such address." } };
  const lines = await measures(env);
  return { status: 200, body: { measures: search(params.get("q") ?? "", lines) } };
}

/** @param {{request: Request, params: {action: string}, env: object}} context @returns {Promise<Response>} */
export async function onRequest(context) {
  const { searchParams } = new URL(context.request.url);
  const { status, body } = await answer(context.params.action, searchParams, context.env);
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json", "cache-control": "no-store" },
  });
}
