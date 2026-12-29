/**
 * What happens after an allowed request (ACCESS-008): the door tells the registered functions what was read.
 * A counter calls register when its file is loaded.
 *
 * @typedef {'portal' | 'explorer' | 'program'} Reader
 * @typedef {(address: string, reader: Reader, env: object) => unknown} Counter address: the path without "?...".
 */

/** @type {Set<Counter>} */
const counters = new Set();

/** Adds a function; the same function counts once. @param {Counter} counter */
export function register(counter) {
  counters.add(counter);
}

/**
 * The kind of reader: "program" for an address below /api/programs/, "explorer" for one below /api/explorer/ or asked
 * for by a page whose path is /explorer or begins with /explorer/ (header Referer), else "portal".
 * @param {Request} request @returns {Reader}
 */
export function readerOf(request) {
  const { pathname } = new URL(request.url);
  if (pathname.startsWith('/api/programs/')) return 'program';
  if (pathname.startsWith('/api/explorer/')) return 'explorer';
  const page = refererPath(request);
  if (page === '/explorer' || page.startsWith('/explorer/')) return 'explorer';
  return 'portal';
}

/**
 * The path of the page that asked, or "" when the header is missing or is no address.
 * @param {Request} request @returns {string}
 */
function refererPath(request) {
  const referer = request.headers.get('referer');
  if (!referer) return '';
  try {
    return new URL(referer).pathname;
  } catch (fault) {
    if (fault instanceof TypeError) return '';
    throw fault;
  }
}

/**
 * Calls every registered function with the path, the kind of reader and context.env, by context.waitUntil, so that
 * nobody waits for them. One that fails changes nothing for the others. Never throws.
 * @param {{request: Request, env: object, waitUntil: (work: Promise<unknown>) => void}} context
 */
export function tell(context) {
  const { pathname } = new URL(context.request.url);
  const reader = readerOf(context.request);
  for (const counter of counters) {
    const work = Promise.resolve().then(() => counter(pathname, reader, context.env));
    context.waitUntil(work.catch((fault) => console.error('counter failed', fault)));
  }
}
