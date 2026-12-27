/**
 * The way in for AI assistants (PUBL-013): the Model Context Protocol over "Streamable HTTP" at /api/programs/mcp.
 *
 * One POST holds one JSON-RPC message; the answer is JSON. There is no session and no stream, and nothing is kept.
 * The version of 28 July 2026 names itself in the header "MCP-Protocol-Version" and in params._meta, field
 * "io.modelcontextprotocol/protocolVersion". The older ones, 2025-11-25, 2025-06-18 and 2025-03-26, begin with
 * "initialize"; many assistants still use them.
 *
 *   server/discover   {"resultType": "complete", "supportedVersions": ["2026-07-28", and the older ones],
 *                      "capabilities": {"tools": {}}, "instructions", "ttlMs": 3600000, "cacheScope": "private"}
 *   initialize        {"protocolVersion": the version asked for, or 2025-11-25 when it is not known,
 *                      "capabilities": {"tools": {}}, "serverInfo": {"name": "zohelo-data", "version": "1"}}
 *   ping              {}
 *   tools/list        {"resultType": "complete", "tools": TOOLS, "ttlMs": 3600000, "cacheScope": "private"}
 *   tools/call        call() of portal/worker/src/programs/tools.js with answer() of [action].js
 *
 * A message without "id" is 202 without a body. Errors: another version 400 and -32022 with data {"supported",
 * "requested"}; header and _meta that differ 400 and -32020; an unknown method 404 and -32601; an unknown tool 200 and
 * -32602; no JSON 400 and -32700; no message (no "method") 400 and -32600. GET and DELETE are 405. A header "Origin"
 * of another address than the own one is 403.
 *
 * @param {{request: Request, env: object}} context @returns {Promise<Response>}
 */
export async function onRequest(context) {}
