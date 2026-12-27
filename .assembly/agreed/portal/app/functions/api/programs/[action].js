/**
 * The three things for programs (PUBL-011): search, describe, values. Nothing else has an address here.
 *
 *   GET /api/programs/search?q=bezrobocie                       {"measures": [...]}, see search.js
 *   GET /api/programs/describe?measure=unemployment_rate        see describe.js
 *   GET /api/programs/values?measure=unemployment_rate&area=PL&period=2026
 *                                                               {"measure": "unemployment_rate", "values": [...]}
 *
 * area holds one or more areas with "," between, an area named twice counts once; period as in valuesOf() of ask.js.
 * Every other name and every other way of asking (POST, PUT, DELETE) is 404 {"error": "There is no such address."}.
 * A name that no measure has is 404 {"error": "There is no measure with this name."}, a wrong or missing area or period
 * 400 with the words of valuesOf(), and 503 {"error": "The tables do not answer now. Try again later."} when they fail.
 * All answers are JSON with "cache-control: no-store". The door (functions/_middleware.js) has checked the key before.
 *
 * From PUBL-012 on: "nearest" (three names) beside the error of a wrong name; "in_all" and "next" beside the values,
 * asked for with &skip=10000 (a whole number, else 400 "This part is not known."); &total=sum or average gives
 * {"measure", "totals": [...]} instead of the values; a way that is not allowed is 400 with the reason, and a total of
 * more than 10,000 values 400 "A total is made from at most 10,000 values. Ask for fewer."; 429 after 9 GB. Only
 * questions for values are counted and refused, search and describe read no table.
 */

/**
 * One answer without the frame of the web, also for the way in for AI assistants.
 * @param {string} action @param {URLSearchParams} params @param {object} env
 * @returns {Promise<{status: number, body: object}>}
 */
export async function answer(action, params, env) {}

/** @param {{request: Request, params: {action: string}, env: object}} context @returns {Promise<Response>} */
export async function onRequest(context) {}
