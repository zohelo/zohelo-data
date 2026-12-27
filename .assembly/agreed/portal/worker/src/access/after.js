/**
 * What happens after an allowed request (ACCESS-008): the door tells the registered functions what was read.
 * A counter calls register when its file is loaded.
 *
 * @typedef {'portal' | 'explorer' | 'program'} Reader
 * @typedef {(address: string, reader: Reader, env: object) => unknown} Counter address: the path without "?...".
 */

/** Adds a function; the same function counts once. @param {Counter} counter */
export function register(counter) {}

/**
 * The kind of reader: "program" for an address below /api/programs/, "explorer" for one below /api/explorer/ or asked
 * for by a page whose path is /explorer or begins with /explorer/ (header Referer), else "portal".
 * @param {Request} request @returns {Reader}
 */
export function readerOf(request) {}

/**
 * Calls every registered function with the path, the kind of reader and context.env, by context.waitUntil, so that
 * nobody waits for them. One that fails changes nothing for the others. Never throws.
 * @param {{request: Request, env: object, waitUntil: (work: Promise<unknown>) => void}} context
 */
export function tell(context) {}
