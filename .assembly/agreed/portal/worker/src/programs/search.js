/**
 * The list of measures for programs (PUBL-011), from the file of EXPL-001.
 *
 * @typedef {{publisher: string, unit: string, checked: string}} Origin
 * @typedef {{id: string, kpi: boolean, name_en: string, name_pl: string, unit: string, publisher: string,
 *   subject: string, frequency: string, areas: string[], firstYear: number, lastYear: number,
 *   ways: Array<'sum' | 'average' | 'last'>, reason: string, public: boolean, table: string,
 *   keys: Record<string, Origin>, block: string}} Line
 */

export const FILE = '06_published/portal/v1/measures.json';

/**
 * All lines, in their order, by env.LAKEHOUSE.get(FILE). The file is an object, {"made": "2026-12-27T03:42:00Z", "measures": [...]};
 * the lines are its "measures". @returns {Promise<Line[]>}
 */
export async function measures(env) {}

/**
 * The lines in which every word of the text is found, in the order of the file; none for an empty text. Compared are
 * id, both names, subject and publisher, in small letters without Polish marks (also "ł"). A word is found when a word
 * of the line begins with it; of a word with 6 letters or more the last two letters do not count, so that
 * "bezrobocie" finds "Stopa bezrobocia".
 * @param {string} text @param {Line[]} lines
 * @returns {Array<{id: string, name: string, name_pl: string, unit: string, publisher: string, years: string}>}
 *   name is the English one; years is "2004 to 2026"
 */
export function search(text, lines) {}
