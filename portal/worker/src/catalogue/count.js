/**
 * Counts what is read (CAT-012). Loading the file registers count with ../access/after.js; the server loads it
 * (PORT-024). An address below /api/ is counted when it names what is read by a part "kpi" or "table" and the name
 * after it: /api/published/v1/kpi/unemployment_rate/latest.json, /api/programs/values/table/gold.dim_sex. An address
 * that names it only behind "?" is not counted.
 */
import { register } from "../access/after.js";

const KPI_NAME = /^[a-z0-9_]+$/;
const TABLE_NAME = /^[a-z0-9_]+\.[a-z0-9_]+$/;

/**
 * The part of a path segment decoded, or "" when it cannot be decoded.
 * @param {string} part
 * @returns {string}
 */
function decoded(part) {
  try {
    return decodeURIComponent(part);
  } catch (fault) {
    if (fault instanceof URIError) return "";
    throw fault;
  }
}

/** "kpi:unemployment_rate", "gold.dim_sex" or "" when the address names nothing. @param {string} address */
export function nameOf(address) {
  const [path] = address.split("?");
  if (!path.startsWith("/api/")) return "";
  const parts = path.slice("/api/".length).split("/");
  const at = parts.findIndex((part) => part === "kpi" || part === "table");
  if (at < 0 || at + 1 >= parts.length) return "";
  const name = decoded(parts[at + 1]);
  if (parts[at] === "kpi") return KPI_NAME.test(name) ? `kpi:${name}` : "";
  return TABLE_NAME.test(name) ? name : "";
}

/**
 * Writes one small file _control/reads/<day>/<id>.json with { name, reader, day } to env.LAKEHOUSE; the day is that of
 * UTC. warehouse/catalogue/reads.py adds them up (CAT-009).
 * @param {string} address @param {'portal' | 'explorer' | 'program'} reader @param {{ LAKEHOUSE: R2Bucket }} env
 */
export async function count(address, reader, env) {
  const name = nameOf(address);
  if (!name) return;
  const day = new Date().toISOString().slice(0, 10);
  await env.LAKEHOUSE.put(`_control/reads/${day}/${crypto.randomUUID()}.json`, JSON.stringify({ name, reader, day }));
}

register(count);
