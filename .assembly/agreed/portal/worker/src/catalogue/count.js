/**
 * Counts what is read (CAT-012). Loading the file registers count with ../access/after.js; the door loads it
 * (ACCESS-012). An address below /api/ is counted when it names what is read by a part "kpi" or "table" and the name
 * after it: /api/published/v1/kpi/unemployment_rate/latest.json, /api/programs/values/table/gold.dim_sex. An address
 * that names it only behind "?" is not counted.
 */

/** "kpi:unemployment_rate", "gold.dim_sex" or "" when the address names nothing. @param {string} address */
export function nameOf(address) {}

/**
 * Writes one small file _control/reads/<day>/<id>.json with { name, reader, day } to env.LAKEHOUSE; the day is that of
 * UTC. warehouse/catalogue/reads.py adds them up (CAT-009).
 * @param {string} address @param {'portal' | 'explorer' | 'program'} reader @param {{ LAKEHOUSE: R2Bucket }} env
 */
export async function count(address, reader, env) {}
