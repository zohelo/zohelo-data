/*
What the checks of the explorer share: a list of measures, what exists for them, and values that can be told in advance. It stands
directly in the folder proof, so it is a tool and no check.

  LINES, line(id, more)     lines of measures.json (.assembly/agreed/warehouse/explorer/measures_file.py)
  block(id, more)           what exists for a measure (.assembly/agreed/portal/app/src/explorer/measure/load.ts)
  lake(blocks, lines)       the storage with both
  explorer(page, more)      opens a page of the explorer below src/explorer. Its readValues() is a stand-in that gives value(...) for
                            every combination at once; `special` changes that per opening:
                              values   { "births|TERC:02|2025|sex=M": [null, "secret"] }     [value, code]
                              failed   measures that cannot be read: Error("HTTP 503")
                              held     true: nothing comes until go(); the stand-in obeys signal and calls onProgress(share) by share(0.4)
                            A function gives it anew for every call of readValues().
                            again({ special, visit, files }) opens it once more in a new window.
  loads(screen)             the choices that were read, one entry per call
  grid(screen)              the table that is seen: { head: rows of texts, rows: [{ heads, cells }] }
  soon(read, wanted)        reads until it is what is wanted, at most 5 seconds; gives what was read last
  number("1,234.5 p")       1234.5

  births       GUS, persons, 2003 to 2025, Poland and its 16 voivodeships, sex (total, women, men), may be added up
  registered_unemployment_rate   a KPI of GUS, percent, 2003 to 2025, the same areas, may not be added up
  wages        GUS, PLN, 2003 to 2025, the same areas       wages_monthly    the same by month, 2024 and 2025
  population   a KPI of GUS and Eurostat, million, 2016 to 2025, Poland
  gdp          Eurostat, EUR, 2003 to 2025, 27 countries of the EU, 5 others and the EU as a whole
  short        GUS, 3 years      ages       GUS, sex and age
  rural        GUS, 20 years, 2,477 communes, 9 members of a breakdown
*/
import { mount, plain } from "./browser.mjs";

const NAMES = { "02": "dolnośląskie", "04": "kujawsko-pomorskie", "06": "lubelskie", "08": "lubuskie", 10: "łódzkie", 12: "małopolskie", 14: "mazowieckie", 16: "opolskie", 18: "podkarpackie", 20: "podlaskie", 22: "pomorskie", 24: "śląskie", 26: "świętokrzyskie", 28: "warmińsko-mazurskie", 30: "wielkopolskie", 32: "zachodniopomorskie" };
export const EU = ["AT", "BE", "BG", "CY", "CZ", "DE", "DK", "EE", "EL", "ES", "FI", "FR", "HR", "HU", "IE", "IT", "LT", "LU", "LV", "MT", "NL", "PL", "PT", "RO", "SE", "SI", "SK"];
export const area = (key, level, name_pl, name_en = name_pl, parent = "") => ({ key, name_pl, name_en, level, parent });
export const POLAND = area("PL", "country", "Polska", "Poland");
export const VOIVODESHIPS = Object.entries(NAMES).sort(([a], [b]) => a - b).map(([code, name]) => area(`TERC:${code}`, "voivodeship", name));
export const years = (from, to) => Array.from({ length: to - from + 1 }, (_, n) => String(from + n));
const months = years(2024, 2025).flatMap((y) => Array.from({ length: 12 }, (_, n) => `${y}-${String(n + 1).padStart(2, "0")}`));
const member = (key, name_pl, name_en) => ({ key, name_pl, name_en });
export const SEX = { name: "sex", name_pl: "Płeć", name_en: "Sex", total: "_T", members: [member("_T", "ogółem", "total"), member("F", "kobiety", "women"), member("M", "mężczyźni", "men")] };
export const AGE = { name: "age", name_pl: "Wiek", name_en: "Age", total: "TOTAL", members: [member("TOTAL", "ogółem", "all ages"), member("Y0", "0-14 lat", "0 to 14 years"), member("Y15", "15 lat i więcej", "15 years and more")] };
const RATE = "A rate cannot be added up.";

export const line = (id, more = {}) => {
  const publisher = more.publisher ?? "GUS";
  const unit = more.unit ?? "persons";
  const { firstYear, lastYear } = { firstYear: 2003, lastYear: 2025, ...more };
  return { id, kpi: false, name_en: id, name_pl: id, unit, publisher, subject: "population", frequency: "A", areas: ["country", "voivodeship"], firstYear, lastYear, ways: ["sum"], reason: "", public: true, table: "gold.fact_population_annual", keys: { [id]: { publisher, unit, checked: "2026-12-23" } }, block: id, ...more };
};
const both = { "gus:POP": { publisher: "GUS", unit: "million", checked: "2026-12-23" }, "eurostat:POP": { publisher: "Eurostat", unit: "million", checked: "2026-12-20" } };
export const LINES = [
  line("population", { kpi: true, name_en: "Population", name_pl: "Ludność", unit: "million", firstYear: 2016, areas: ["country"], keys: both }),
  line("registered_unemployment_rate", { kpi: true, name_en: "Registered unemployment rate", name_pl: "Stopa bezrobocia rejestrowanego", unit: "percent", subject: "labour", ways: [], reason: RATE }),
  line("ages", { name_en: "Births by age", name_pl: "Urodzenia według wieku" }),
  line("births", { name_en: "Births", name_pl: "Urodzenia" }),
  line("gdp", { name_en: "Gross domestic product", name_pl: "Produkt krajowy brutto", unit: "EUR", publisher: "Eurostat", subject: "economy", areas: ["country"], ways: [], reason: RATE }),
  line("rural", { name_en: "People in communes", name_pl: "Ludność gmin", areas: ["commune"], firstYear: 2006 }),
  line("short", { name_en: "Three years", name_pl: "Trzy lata", firstYear: 2023 }),
  line("wages", { name_en: "Wages", name_pl: "Wynagrodzenia", unit: "PLN", subject: "labour", ways: [], reason: RATE }),
  line("wages_monthly", { name_en: "Wages by month", name_pl: "Wynagrodzenia według miesięcy", unit: "PLN", subject: "labour", frequency: "M", firstYear: 2024, ways: [], reason: RATE }),
  line("gus:POP", { name_en: "Population, state on 31 December", name_pl: "Ludność, stan 31 XII", unit: "million", firstYear: 2016, areas: ["country"] }),
  line("eurostat:POP", { name_en: "Population on 1 January", name_pl: "Ludność 1 stycznia", unit: "million", publisher: "Eurostat", firstYear: 2016, areas: ["country"] }),
];

export const communes = (count) => Array.from({ length: count }, (_, n) => area(`TERC:${String(2 * ((n % 16) + 1)).padStart(2, "0")}${String(n).padStart(5, "0")}`, "commune", `gmina ${n}`, `commune ${n}`, `TERC:${String(2 * ((n % 16) + 1)).padStart(2, "0")}`));
const country = (key) => (key === "PL" ? POLAND : area(key, "country", `kraj ${key}`, `Country ${key}`));
const nine = { name: "group", name_pl: "Grupa", name_en: "Group", total: "G0", members: Array.from({ length: 9 }, (_, n) => member(`G${n}`, `grupa ${n}`, `group ${n}`)) };
const PARTS = {
  births: { breakdowns: [SEX] },
  ages: { breakdowns: [SEX, AGE] },
  gdp: { areas: [...["EU27"].map((key) => area(key, "aggregate", "Unia Europejska", "European Union")), ...["CH", "NO", "TR", "UK", "US", ...EU].map(country)] },
  short: { periods: years(2023, 2025) },
  wages_monthly: { periods: months },
  population: { areas: [POLAND], periods: years(2016, 2025), definition_en: "Residents on 31 December." },
  "gus:POP": { areas: [POLAND], periods: years(2016, 2025), definition_en: "Residents on 31 December." },
  "eurostat:POP": { areas: [POLAND], periods: years(2016, 2025), definition_en: "Residents on 1 January.", publisher: "Eurostat", link: "https://ec.europa.eu/eurostat" },
  rural: { areas: communes(2477), periods: years(2006, 2025), breakdowns: [nine] },
};
export const block = (id, more = {}) => ({
  measure: id,
  definition_pl: `Definicja: ${id}.`,
  definition_en: `Definition of ${id}.`,
  publisher: "GUS",
  link: "https://stat.gov.pl",
  terms: "Free use with credit.",
  loaded: "2026-12-23",
  areas: [POLAND, ...VOIVODESHIPS],
  periods: years(2003, 2025),
  breakdowns: [],
  keys: { [id]: 1 },
  combinations: {},
  limits: {},
  files: [{ key: `04_gold/${id}.parquet`, bytes: 1000 }],
  ...PARTS[id],
  ...more,
});
const LIST = "06_published/portal/v1/measures.json";
/** The storage; `blocks` changes what exists: { births: { limits: {...} } }. */
export const lake = (blocks = {}, lines = LINES) => ({
  [LIST]: { made: "2026-12-27T03:42:00Z", measures: lines },
  ...Object.fromEntries(lines.map(({ id, block: name }) => [`06_published/portal/v1/blocks/${name}.json`, block(id, blocks[id])])),
});

/** The value of the stand-in: another one for every combination, 5 digits, the same in the browser and here. */
export const value = (measure, place, period, breakdowns = "") => {
  let n = 7;
  for (const sign of `${measure}|${place}|${period}|${breakdowns}`) n = (n * 31 + sign.codePointAt(0)) % 89_989;
  return 10_000 + n;
};
const READ = `
const value = ${value};
let blocks = {};
const pause = () => new Promise((done) => setTimeout(done, 5));
window.loads = [];
export async function readValues(choice, { signal, onProgress } = {}) {
  window.loads.push(JSON.parse(JSON.stringify(choice)));
  const special = await (await fetch("/proof/special")).json();
  window.share = (part) => onProgress?.(part);
  if (special.held) await new Promise((done, stop) => { window.go = done; signal?.addEventListener("abort", () => stop(new DOMException("stopped", "AbortError"))); });
  if (signal?.aborted) throw new DOMException("stopped", "AbortError");
  if (special.failed?.includes(choice.measure)) throw new Error("HTTP 503");
  const block = (blocks[choice.measure] ??= await (await fetch("/proof/block?" + encodeURIComponent(choice.measure))).json());
  let combinations = [{}];
  for (const part of block.breakdowns) combinations = combinations.flatMap((c) => (choice.breakdowns?.[part.name] ?? [part.total]).map((m) => ({ ...c, [part.name]: m })));
  const found = [];
  for (const area of choice.areas) for (const period of choice.periods) for (const breakdowns of combinations) {
    const name = Object.entries(breakdowns).map(([k, m]) => k + "=" + m).join(",");
    const outside = Object.entries(breakdowns).some(([k, m]) => { const limit = block.limits[k + "=" + m]; return limit && (period < limit[0] || period > limit[1]); });
    if (outside || !block.areas.some((a) => a.key === area) || !block.periods.includes(period)) continue;
    const given = special.values?.[[choice.measure, area, period, name].filter(Boolean).join("|")];
    found.push({ area, period, breakdowns, value: given ? given[0] : value(choice.measure, area, period, name), code: given?.[1] ?? "" });
  }
  await pause();
  return found;
}`;

/** page: the file below src/explorer without its ending, for example "table/page". */
export async function explorer(page, { special = {}, files = lake(), extra = {}, answers, ...how } = {}) {
  const answer = (now, held) => async (path, request) => {
    if (path === "/proof/special") return Response.json(typeof now === "function" ? now() : now);
    if (path.startsWith("/proof/block?")) {
      const id = decodeURIComponent(path.split("?")[1]);
      const name = held[LIST].measures.find((m) => m.id === id)?.block ?? id;
      return Response.json(held[`06_published/portal/v1/blocks/${name}.json`]);
    }
    return answers?.(path, request);
  };
  const first = await mount({ page: `src/explorer/${page}.tsx`, files, extra: { "explorer/values/read.ts": READ, ...extra }, answers: answer(special, files), ...how });
  const again = (other = {}) => first.again({ ...other, files: other.files ?? files, answers: other.answers ?? answer(other.special ?? special, other.files ?? files) });
  return Object.assign({}, first, { again });
}
export const loads = (screen) => screen.page.evaluate(() => window.loads);
export const number = (text) => Number(String(text).replace(/[^\d.-]/g, "") || NaN);
export async function soon(read, wanted) {
  const end = Date.now() + 5000;
  for (;;) {
    const found = await read().catch((error) => `not there: ${error.message.split("\n")[0]}`);
    if (JSON.stringify(found) === JSON.stringify(wanted) || Date.now() > end) return found;
    await new Promise((done) => setTimeout(done, 60));
  }
}
export const grid = async ({ page }) => {
  await page.locator("table tbody tr").first().waitFor();
  const read = await page.locator("table").first().evaluate((table) => {
    const texts = (cells) => [...cells].map((c) => c.innerText);
    return { head: [...(table.tHead?.rows ?? [])].map((r) => texts(r.cells)), rows: [...table.tBodies].flatMap((b) => [...b.rows]).map((r) => ({ heads: texts(r.querySelectorAll("th")), cells: texts(r.querySelectorAll("td")) })) };
  });
  return { head: read.head.map((r) => r.map(plain)), rows: read.rows.map(({ heads, cells }) => ({ heads: heads.map(plain), cells: cells.map(plain) })) };
};
