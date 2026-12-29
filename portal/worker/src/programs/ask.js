/**
 * One question to the tables of Gold (PUBL-010) through Basin SQL of Cloudflare, called R2 SQL before 2026.
 *
 * @typedef {{PLATFORM_ACCOUNT_ID: string, TABLES_BUCKET: string, TABLES_READ_TOKEN: string}} Keys
 * @typedef {{rows: Array<Record<string, unknown>>, bytes: number, seconds: number}} Answer
 */

const SQL_HOST = "https://api.sql.cloudflarestorage.com/api/v1/accounts";

/**
 * Sends one POST with the query and returns its rows, the bytes scanned and the seconds it took.
 * When the status is not 2xx or "success" is false it throws Error("the tables did not answer: <status>").
 * The error never holds the token, the question or the text of the answer.
 * @param {string} sql @param {Keys} env @returns {Promise<Answer>}
 */
export async function ask(sql, env) {
  const address = `${SQL_HOST}/${env.PLATFORM_ACCOUNT_ID}/basin-sql/query/${env.TABLES_BUCKET}`;
  const start = performance.now();
  const response = await fetch(address, {
    method: "POST",
    headers: { authorization: `Bearer ${env.TABLES_READ_TOKEN}`, "content-type": "application/json" },
    body: JSON.stringify({ query: sql }),
    timeout: 60000,
  });
  if (!response.ok) throw new Error(`the tables did not answer: ${response.status}`);
  const body = JSON.parse(await response.text());
  if (!body.success) throw new Error(`the tables did not answer: ${response.status}`);
  const seconds = (performance.now() - start) / 1000;
  return { rows: body.result.rows, bytes: body.result.metrics.bytes_scanned, seconds };
}
