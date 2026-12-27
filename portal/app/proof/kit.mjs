/*
The page of the research kit on made-up measures, for the checks of KITS-003 to KITS-006.

  const state = made();                          what the storage holds; a check changes it between two visits
  const kit = await openKit(state);              the page /kit on this machine, new; openKit(state, { visit }) at an address
  await kit.choose(["Unemployment", "Wages"], "voivodeship", 2016, 2025)
  const file = await kit.save();                 { table, kind, files, sha }: what the page gave to saveWith of
                                                 explorer/save/save.ts; a Parquet file is a Buffer
  await kit.visit(address, now)                  opens an address in the same browser, at another time
  kit.steps                                      how often something was clicked, typed or chosen

The parts of the explorer have the names in .assembly/agreed/portal/app/src/explorer/ and answer from `state`: loadMeasures of
list/filters.ts, loadBlock of measure/load.ts, readValues of values/read.ts, saveWith of save/save.ts.
*/
import { createHash } from "node:crypto";
import { mount, once, plain } from "./browser.mjs";

export const AREAS = Array.from({ length: 16 }, (_, n) => ({ key: `TERC:${String(2 * n + 2).padStart(2, "0")}`, name_pl: `Obszar ${n + 1}`, name_en: `Area ${n + 1}`, level: "voivodeship", parent: "PL" }));
const RATE = "A rate cannot be added up.";

export const line = (id, name_en, more = {}) => ({
  id, kpi: true, name_en, name_pl: name_en, unit: "percent", publisher: "GUS", subject: "labour", frequency: "A", areas: ["country", "voivodeship"],
  firstYear: 2010, lastYear: 2025, ways: ["sum"], reason: "", public: true, table: "gold.fact_labour_annual", keys: {}, block: `block-${id}`, ...more,
});

/** Three yearly and two monthly measures; `missing` and `secret` are cells such as "wages TERC:04 2020". */
export const made = (more = {}) => ({
  lines: [
    line("unemployment", "Unemployment rate", { ways: ["average", "last"], reason: RATE }),
    line("wages", "Average wage", { unit: "PLN", ways: ["average"] }),
    line("births", "Live births", { unit: "persons" }),
    line("rate_month", "Monthly unemployment rate", { frequency: "M", ways: ["average", "last"], reason: RATE }),
    line("births_month", "Monthly births", { frequency: "M", unit: "persons", ways: ["sum", "average"] }),
  ],
  loaded: "2026-12-23",
  missing: [],
  secret: [],
  /** Cells with another value than usual. */
  changed: {},
  ...more,
});

/** The value of a cell: another one for every measure, area and period. */
export function valueOf(state, measure, area, period) {
  const cell = `${measure} ${area} ${period}`;
  if (state.missing.includes(cell)) return undefined;
  if (state.secret.includes(cell)) return { value: null, code: "secret" };
  const [year, part = "0"] = period.split(/-[QS]?/);
  const usual = measure.length * 1000 + Number(area.replace(/\D/g, "") || 0) * 10 + (Number(year) - 2000) + Number(part) / 100;
  return { value: state.changed[cell] ?? usual, code: "" };
}

const STAND_INS = {
  "explorer/list/filters.ts": `export const loadMeasures = () => fetch("/proof/lines").then((r) => r.json());`,
  "explorer/measure/load.ts": `export const loadBlock = (block) => fetch("/proof/block?" + new URLSearchParams({ block })).then((r) => r.json());`,
  "explorer/values/read.ts": `export const readValues = (choice) => fetch("/proof/values?" + new URLSearchParams({ choice: JSON.stringify(choice) })).then((r) => r.json());`,
  "explorer/save/save.ts": `
    const packed = (v) => (v instanceof Uint8Array ? { bytes: btoa(Array.from(v, (b) => String.fromCharCode(b)).join("")) } : v);
    const file = (table, kind, files) => new Blob([JSON.stringify({ table, kind, files: Object.fromEntries(Object.entries(files).map(([n, v]) => [n, packed(v)])) })]);
    export const saveWith = async (table, kind, files) => file(table, kind, files);
    export const save = async (table, kind) => file(table, kind, {});`,
};

function answer(state, path) {
  const url = new URL(path, "http://localhost");
  if (url.pathname === "/proof/lines") return Response.json(state.lines);
  if (url.pathname === "/proof/block") {
    const measure = state.lines.find((l) => l.block === url.searchParams.get("block"));
    const areas = [{ key: "PL", name_pl: "Polska", name_en: "Poland", level: "country", parent: "" }, ...AREAS];
    return Response.json({
      measure: measure.id, definition_pl: "Opis", definition_en: `What ${measure.name_en} is.`, publisher: "GUS", link: "https://stat.gov.pl/", terms: "CC BY 4.0",
      areas, periods: ["2024", "2025"], breakdowns: [], limits: [], files: [], loaded: measure.loaded ?? state.loaded,
    });
  }
  if (url.pathname === "/proof/values") {
    const { measure, areas, periods } = JSON.parse(url.searchParams.get("choice"));
    const values = areas.flatMap((area) => periods.map((period) => ({ area, period, breakdowns: {}, ...valueOf(state, measure, area, period) })));
    return Response.json(values.filter((v) => v.code !== undefined));
  }
  return undefined;
}

let current;
// `extra` puts the stand-ins in place of the real parts of the explorer, so the check does not depend on them.
const page = once(() => mount({ page: "src/kit/page.tsx", extra: STAND_INS, visit: "/kit", answers: (path) => answer(current, path) }));

/** Opens the page of the kit in a browser of its own. */
export async function openKit(state, { visit = "/kit", now = "2026-12-27T10:00:00Z" } = {}) {
  current = state;
  const screen = await (await page()).again({ visit: "/empty" });
  const at = screen.page;
  const kit = {
    screen,
    page: at,
    steps: 0,
    state,
    text: screen.text,
    says: screen.says,
    async visit(address, time) {
      current = kit.state;
      await at.clock.setFixedTime(new Date(time));
      await at.goto(screen.address + address, { waitUntil: "load" });
      await at.getByRole("button", { name: "Add a measure" }).waitFor();
      kit.steps += 1;
    },
    async add(name) {
      await at.getByRole("button", { name: "Add a measure" }).click();
      await at.getByRole("searchbox", { name: "Find a measure" }).fill(name);
      await at.getByRole("option", { name }).first().click();
      kit.steps += 3;
    },
    async choose(names, level, from, to) {
      for (const name of names) await kit.add(name);
      await at.getByRole("combobox", { name: "Areas" }).selectOption(level);
      await at.getByRole("combobox", { name: "From" }).selectOption(String(from));
      await at.getByRole("combobox", { name: "To" }).selectOption(String(to));
      kit.steps += 3;
    },
    /** The choice as the page shows it. */
    async choice() {
      const names = await at.getByRole("table", { name: "Columns" }).getByRole("rowheader").allInnerTexts();
      const picked = [];
      for (const name of ["Areas", "From", "To"]) picked.push(await at.getByRole("combobox", { name }).inputValue());
      return [...names.map(plain), ...picked].join(" ");
    },
    async save() {
      const [download] = await Promise.all([at.waitForEvent("download", { timeout: 15_000 }), at.getByRole("button", { name: "Save dataset" }).click()]);
      kit.steps += 1;
      const parts = [];
      for await (const part of await download.createReadStream()) parts.push(part);
      const all = Buffer.concat(parts);
      const { table, kind, files } = JSON.parse(all.toString("utf8"));
      for (const [name, content] of Object.entries(files)) if (content?.bytes !== undefined) files[name] = Buffer.from(content.bytes, "base64");
      return { table, kind, files, name: download.suggestedFilename(), sha: createHash("sha256").update(all).digest("hex") };
    },
    /** The end of the address, as it stands in the browser now. */
    address: () => new URL(at.url()).pathname + new URL(at.url()).search,
  };
  await kit.visit(visit, now);
  return kit;
}

/** The rows of a CSV text as objects; quotes as the standard has them. */
export function csv(text) {
  const rows = [[""]];
  let quoted = false;
  for (let i = 0; i < text.length; i++) {
    const sign = text[i];
    const row = rows.at(-1);
    if (quoted && sign === '"' && text[i + 1] === '"') row[row.length - 1] += text[++i];
    else if (sign === '"') quoted = !quoted;
    else if (sign === "," && !quoted) row.push("");
    else if (sign === "\n" && !quoted) rows.push([""]);
    else if (sign !== "\r" || quoted) row[row.length - 1] += sign;
  }
  const [head, ...body] = rows.filter((row) => row.length > 1 || row[0]);
  return body.map((row) => Object.fromEntries(head.map((name, n) => [name, row[n]])));
}
