/**
 * The three things in the common form for AI assistants, the Model Context Protocol (PUBL-013).
 *
 * @typedef {(action: 'search' | 'describe' | 'values', params: URLSearchParams) =>
 *   Promise<{status: number, body: object}>} Answer the function answer of functions/api/programs/[action].js
 */

/**
 * search {"q"}, describe {"measure"}, get_values {"measure", "area", "period", "total", "skip"}: each with "name",
 * "title", "description" in one or two plain sentences and "inputSchema" (type object, required names, a description
 * for every property, "additionalProperties": false).
 */
export const TOOLS = [];

/**
 * Calls one tool: the result of "tools/call", {"resultType": "complete", "content": [{"type": "text", "text"}],
 * "structuredContent": the body, "isError": false}. The text of get_values has one line for each value,
 * "2026-11 PL: 5.0 percent, provisional, GUS, 2026-12-23" (a whole number of percent gets one decimal; no value is
 * "no value"), then "25,000 in all" and the next "skip" when there are more; the other two give the body as JSON. An
 * answer that is not 200 has "isError": true and as text its "error", then "Nearest names: a, b, c" when it has them.
 * @param {string} name @param {object} input @param {Answer} answer
 * @returns {Promise<object | null>} null when there is no such tool
 */
export async function call(name, input, answer) {}
