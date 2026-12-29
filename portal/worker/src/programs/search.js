/**
 * The list of measures for programs (PUBL-011), from the file of EXPL-001.
 *
 * @typedef {{publisher: string, unit: string, checked: string}} Origin
 * @typedef {{id: string, kpi: boolean, name_en: string, name_pl: string, unit: string, publisher: string,
 *   subject: string, frequency: string, areas: string[], firstYear: number, lastYear: number,
 *   ways: Array<'sum' | 'average' | 'last'>, reason: string, public: boolean, table: string,
 *   keys: Record<string, Origin>, block: string}} Line
 */

export const FILE = "06_published/portal/v1/measures.json";

const LONG = 6;
const ENDING = 2;

/**
 * All lines of the file, in its order, by env.LAKEHOUSE.get(FILE).
 * @param {{LAKEHOUSE: {get: (key: string) => Promise<{json: () => Promise<Line[]>} | null>}}} env
 * @returns {Promise<Line[]>}
 */
export async function measures(env) {
  const object = await env.LAKEHOUSE.get(FILE);
  if (!object) throw new Error(`the file ${FILE} is missing`);
  return object.json();
}

/**
 * The lines in which every word of the text is found, in the order of the file; none for an empty text. Compared are
 * id, both names, subject and publisher, in small letters without Polish marks (also "ł"). A word is found when a word
 * of the line begins with it; of a word with 6 letters or more the last two letters do not count, so that
 * "bezrobocie" finds "Stopa bezrobocia".
 * @param {string} text @param {Line[]} lines
 * @returns {Array<{id: string, name: string, name_pl: string, unit: string, publisher: string, years: string}>}
 *   name is the English one; years is "2004 to 2026"
 */
export function search(text, lines) {
  const asked = wordsOf(text).map(stem);
  if (asked.length === 0) return [];
  return lines.filter((line) => matches(asked, haystack(line))).map(told);
}

/**
 * Lowercase text without Polish marks.
 * @param {string} text @returns {string}
 */
function plain(text) {
  return text.toLowerCase().replaceAll("ł", "l").normalize("NFD").replace(/\p{M}/gu, "");
}

/**
 * The words of a text, in small letters without marks.
 * @param {string} text @returns {string[]}
 */
function wordsOf(text) {
  return plain(text).split(/[^\p{L}\p{N}]+/u).filter((word) => word !== "");
}

/**
 * The part of a word of the text that must begin a word of a line.
 * @param {string} word @returns {string}
 */
function stem(word) {
  return word.length >= LONG ? word.slice(0, -ENDING) : word;
}

/**
 * The words in which a line can be found.
 * @param {Line} line @returns {string[]}
 */
function haystack(line) {
  return [line.id, line.name_en, line.name_pl, line.subject, line.publisher]
    .filter((text) => typeof text === "string")
    .flatMap(wordsOf);
}

/**
 * Whether every stemmed word of the text begins a word of the line.
 * @param {string[]} asked @param {string[]} words @returns {boolean}
 */
function matches(asked, words) {
  return asked.every((part) => words.some((word) => word.startsWith(part)));
}

/**
 * The answer about one line: name, unit, publisher and years.
 * @param {Line} line @returns {{id: string, name: string, name_pl: string, unit: string, publisher: string, years: string}}
 */
function told(line) {
  const origin = Object.values(line.keys ?? {})[0];
  return {
    id: line.id,
    name: line.name_en,
    name_pl: line.name_pl,
    unit: origin ? origin.unit : line.unit,
    publisher: origin ? origin.publisher : line.publisher,
    years: `${line.firstYear} to ${line.lastYear}`,
  };
}
