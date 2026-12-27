/**
 * GET /api/measures (PORT-023): the files of the explorer as they are, behind the sign-in. Without a question it answers
 * 06_published/portal/v1/measures.json, with ?block=<name> 06_published/portal/v1/blocks/<name>.json. Status 404 when
 * the block is not there or its name has other signs than letters, digits, "_", "-", "." and ":"; 503 when the storage
 * cannot be read or measures.json is missing. The explorer reads it (EXPL-004, EXPL-005).
 * @param {{ request: Request, env: { LAKEHOUSE: R2Bucket } }} context @returns {Promise<Response>}
 */
export async function onRequestGet({ request, env }) {}
