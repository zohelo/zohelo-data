/** The limits for programs (PUBL-012). GB are 1,000,000,000 bytes. */

export const MOST = 10_000;
export const GB_A_MONTH = 9;
export const STATE = '_control/state/programs.json';

/**
 * What stands beside a part of the values: {"in_all": "25,000 in all", "next": "/api/programs/values?...&skip=10000"}.
 * next is the same address with the new "skip", "" after the last part.
 * @param {URL} address @param {number} all @param {number} skip how many came before this part
 */
export function part(address, all, skip) {}

/**
 * The total over the areas, one for each period and measure key, or the reason why there is none. Refused when the way
 * is not in line.ways: Error(line.reason). For every total it asks missingMembers(present, all) of
 * portal/app/src/kpis/missingMembers.ts: all is the number of areas asked for, present those with a value.
 * @param {Array<object>} values as valuesOf() in ask.js gives them @param {string[]} areas
 * @param {'sum' | 'average'} way @param {import('./search.js').Line} line
 * @returns {Array<object>} {"value": 120.5, "unit", "period", "date", "source", "note": "1 of 16 missing"}; when too
 *   many are missing "value" is null and "note" the reason
 */
export function total(values, areas, way, line) {}

/**
 * "" while less than 9 GB were read in this month (UTC), else "9 GB were read this month. Questions are answered again
 * from 2027-01-01." The count stands in STATE in env.LAKEHOUSE: {"month": "2026-12", "bytes": 9000000000}.
 * @returns {Promise<string>}
 */
export async function closed(env) {}

/**
 * Adds one question to the count, at least 10,000,000 bytes, as Cloudflare does. The question that reaches 9 GB
 * also writes "source": "programs", "state": "failed" and "reason": the sentence above; from it the health file
 * makes the one alert (ops/runs/health.py, ops/alerts/cause.py). The first question of a new month begins at 0 without
 * them.
 * @param {object} env @param {number} bytes
 */
export async function count(env, bytes) {}
