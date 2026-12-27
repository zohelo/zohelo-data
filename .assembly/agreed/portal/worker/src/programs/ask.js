/**
 * One question to the tables of Gold (PUBL-010, PUBL-011) through Basin SQL of Cloudflare, called R2 SQL before 2026.
 *
 * @typedef {{PLATFORM_ACCOUNT_ID: string, TABLES_BUCKET: string, TABLES_READ_TOKEN: string}} Keys
 * @typedef {{rows: Array<Record<string, unknown>>, bytes: number, seconds: number}} Answer
 */

/**
 * Sends one POST to
 * https://api.sql.cloudflarestorage.com/api/v1/accounts/<PLATFORM_ACCOUNT_ID>/basin-sql/query/<TABLES_BUCKET>
 * with the headers "authorization: Bearer <TABLES_READ_TOKEN>" and "content-type: application/json" and the body
 * {"query": sql}. The answer is {"success": true, "result": {"rows": [...], "metrics": {"bytes_scanned": 12000000}}}.
 * bytes is bytes_scanned; seconds is the time from the question to the read answer, by performance.now().
 * When the status is not 2xx or "success" is false it throws Error("the tables did not answer: <status>"). The error
 * never holds the token, the question or the text of the answer.
 * @param {string} sql @param {Keys} env @returns {Promise<Answer>}
 */
export async function ask(sql, env) {}

/**
 * From PUBL-011 on: the values of one measure. The question is made from prepared text; what the caller wrote is used
 * only after it was compared: an area is letters, digits, ":", "_", "." and "-", at most 40; a period is "2026",
 * "2026-S1", "2026-Q3", "2026-11", "2026-12-24" or two of them with ".." between. Anything else throws
 * RangeError("This area is not known.") or RangeError("This period is not known.") and nothing is asked.
 *
 * It reads line.table joined with gold.dim_series over series_key: totals only (is_total), the measure keys of the
 * line, the areas (geography_key), date_key within the days of the period; ordered by measure_key, geography_key,
 * frequency, date_key and series_key. "all" is the number of values without the limit, from the same question.
 * Dates stand in the question as DATE '2026-01-01'.
 * @param {object} line one line of measures.json, see search.js
 * @param {{areas: string[], period: string, limit?: number, offset?: number}} wanted limit 10000 when left out
 * @param {Keys} env
 * @returns {Promise<{values: Array<object>, all: number, bytes: number}>} one value:
 *   {"value": 5.0, "unit": "percent", "period": "2026-11", "area": "PL", "status": "provisional",
 *    "date": "2026-12-23", "source": "GUS"}; unit, date ("checked") and source ("publisher") are those of its measure
 *   key in line.keys; period follows the frequency of the row; value is null when the publisher gives none.
 */
export async function valuesOf(line, wanted, env) {}
