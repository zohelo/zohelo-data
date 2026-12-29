/** Answers the data explorer: a measure's block with the links of its files, and the parts of a data file of Gold. */

const BLOCKS = "06_published/portal/v1/blocks";
const PLAIN_ID = /^[A-Za-z0-9_.:-]+$/;
const FILE_CACHE = "private, max-age=31536000, immutable";

/** The name of a block's file: the id itself when it is plain, else the first 16 signs of its sha256. */
async function blockName(id) {
  if (PLAIN_ID.test(id)) {
    return id;
  }
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(id));
  const hex = [...new Uint8Array(digest)].map((byte) => byte.toString(16).padStart(2, "0")).join("");
  return hex.slice(0, 16);
}

/** True for a key of Gold that is a data file: it begins with "04_gold/", ends with ".parquet" and has no "..". */
function isDataKey(key) {
  return key.startsWith("04_gold/") && key.endsWith(".parquet") && !key.includes("..");
}

/** The first and last byte of a range of bytes in the header, or null when the header is not one. */
function byteRange(header, size) {
  const match = /^bytes=(\d*)-(\d*)$/.exec(header);
  if (!match || (match[1] === "" && match[2] === "")) {
    return null;
  }
  if (match[1] === "") {
    return { start: Math.max(0, size - Number(match[2])), end: size - 1 };
  }
  const end = match[2] === "" ? size - 1 : Math.min(Number(match[2]), size - 1);
  return { start: Number(match[1]), end };
}

/** The measure's block as it is stored, each of its files given the link to its data. */
async function measureLinks(id, bucket) {
  const object = await bucket.get(`${BLOCKS}/${await blockName(id)}.json`);
  if (!object) {
    return new Response("no such measure", { status: 404 });
  }
  const block = JSON.parse(await object.text());
  block.files = block.files.map((file) => ({ ...file, url: `/api/explorer/links?file=${file.key}` }));
  return new Response(JSON.stringify(block), { headers: { "content-type": "application/json" } });
}

/** The whole data file, or the one range of it that the request asks for. */
async function dataFile(request, bucket, key) {
  const head = await bucket.head(key);
  if (!head) {
    return new Response("no such file", { status: 404 });
  }
  const size = head.size;
  const header = request.headers.get("range");
  const range = header ? byteRange(header, size) : null;
  if (range && range.start > range.end) {
    return new Response(null, { status: 416, headers: { "content-range": `bytes */${size}` } });
  }
  const start = range ? range.start : 0;
  const end = range ? range.end : size - 1;
  const headers = {
    "accept-ranges": "bytes",
    "cache-control": FILE_CACHE,
    "content-length": String(end - start + 1),
  };
  let body = null;
  if (request.method === "GET") {
    const options = range ? { range: { offset: start, length: end - start + 1 } } : {};
    const object = await bucket.get(key, options);
    if (!object) {
      return new Response("no such file", { status: 404 });
    }
    body = object.body;
  }
  if (!range) {
    return new Response(body, { status: 200, headers });
  }
  headers["content-range"] = `bytes ${start}-${end}/${size}`;
  return new Response(body, { status: 206, headers });
}

/** Answers one request: the measure's links, or a data file, or nothing that is there. */
async function answer(request, url, bucket) {
  if (url.searchParams.has("measure")) {
    return measureLinks(url.searchParams.get("measure"), bucket);
  }
  const key = url.searchParams.get("file");
  if (key !== null && isDataKey(key)) {
    return dataFile(request, bucket, key);
  }
  return new Response("not found", { status: 404 });
}

/** Answers a GET or HEAD of the explorer; the storage that does not answer gives 503. */
export async function onRequest({ request, env }) {
  if (request.method !== "GET" && request.method !== "HEAD") {
    return new Response("method not allowed", { status: 405, headers: { allow: "GET, HEAD" } });
  }
  try {
    return await answer(request, new URL(request.url), env.LAKEHOUSE);
  } catch (fault) {
    if (fault instanceof Error) {
      return new Response(`the storage does not answer: ${fault.message}`, { status: 503 });
    }
    throw fault;
  }
}
