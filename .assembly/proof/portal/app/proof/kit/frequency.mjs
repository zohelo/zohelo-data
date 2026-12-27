/*
Scenario check of KITS-004: from months to years by the allowed ways.

Written by the architect before the code. The names stand in .assembly/agreed/portal/app/src/kit/ (frequency.ts, Columns.tsx). In the
table "Columns" a variable with a finer period than the file has a select in the column "In the file", named
"From months to years: <name_en>" ("From quarters to years: ...", "From months to quarters: ..."), with the ways its measure allows; the
values are "sum", "average" and "last", the words those of words(). The first way is chosen without a click. Next to it stands `reason` of
the measure when sum is not among the ways. Columns.tsx hands on every choice through onChange: `convert` (coarser with the way) and `told`
(words of the way); it does so for the first way too, as soon as such a column is there.
*/
import { Cases, mount, once } from "../browser.mjs";
import { line } from "../kit.mjs";

const PROVES = ["portal/app/src/kit/frequency.ts", "portal/app/src/kit/Columns.tsx"];
const [one, two, three, four] = [1, 2, 3, 4].map((n) => `S-KITS-004-${n}`);
const REASON = "A rate cannot be added up.";
const RATE = line("rate", "Unemployment rate", { frequency: "M", ways: ["average", "last"], reason: REASON });
const BIRTHS = line("births", "Live births", { frequency: "M", ways: ["sum", "average"] });
const WAGES = line("wages", "Average wage", { ways: ["average"] });

const parts = once(async () => {
  const screen = await mount({ entry: `import * as program from "@/kit/frequency"; Object.assign(window, { program });` });
  await screen.page.waitForFunction(() => window.program);
  return (name, ...given) => screen.page.evaluate(([n, g]) => window.program[n](...g), [name, given]);
});

/** Columns.tsx with these measures, and what it handed on. */
async function columns(lines, to = "A") {
  const entry = `
    import { useState } from "react";
    import { createRoot } from "react-dom/client";
    import Columns from "@/kit/Columns";
    const values = Array.from({ length: 12 }, (_, n) => ({ area: "PL", period: "2024-" + String(n + 1).padStart(2, "0"), breakdowns: {}, value: n + 1, code: "" }));
    function Test() {
      const [columns, setColumns] = useState(${JSON.stringify(lines.map((l) => ({ name: l.id, line: l })))});
      const told = columns.map((c) => c.name + ": " + (c.told ?? "as it is") + " " + (c.convert ? c.convert(values).map((v) => v.period + " " + v.value).join(", ") : "")).join("; ");
      return <main><Columns columns={columns} to={${JSON.stringify(to)}} onChange={setColumns} /><p data-told>{told}</p></main>;
    }
    createRoot(document.getElementById("root")).render(<Test />);`;
  const { page } = await mount({ entry });
  await page.getByRole("table", { name: "Columns" }).waitFor();
  const told = async (words) => {
    await page.waitForFunction((w) => document.querySelector("[data-told]").textContent.includes(w), words).catch(() => undefined);
    return (await page.locator("[data-told]").textContent()).trim();
  };
  return { page, told, offered: (name) => page.getByRole("combobox", { name }).locator("option").allInnerTexts() };
}
const both = once(() => columns([RATE, WAGES]));

/** The months of 2024, the value is the number of the month; those in `without` are missing. */
const year = (...without) => Array.from({ length: 12 }, (_, n) => n + 1).filter((n) => !without.includes(n)).map((n) => ({ area: "PL", period: `2024-${String(n).padStart(2, "0")}`, breakdowns: {}, value: n, code: "" }));
const coarser = async (values, way, from = "M", to = "A") => (await (await parts())("coarser", values, from, to, way)).map((v) => `${v.period} ${v.value}${v.code ? `, "${v.code}"` : ""}`).join("; ");

const cases = new Cases();
await cases.same(one, "rate, M to A", async () => (await (await parts())("ways", RATE, "A")).join(", "), "average, last");
await cases.same(one, "what the page offers", async () => (await both()).offered("From months to years: Unemployment rate"), ["average of months", "last month"]);
await cases.same(one, "why there is no sum", async () => ((await (await both()).page.locator("main").innerText()).includes(REASON) ? REASON : "no reason"), REASON);
await cases.same(one, "yearly wages stay", async () => (await both()).page.getByRole("combobox").count(), 1);
await cases.same(two, "births, M to A", async () => (await (await parts())("ways", BIRTHS, "A"))[0], "sum");
await cases.same(two, "sum is offered first", async () => {
  const screen = await columns([BIRTHS, WAGES]);
  return [await screen.offered("From months to years: Live births"), await screen.told("sum of months")];
}, [["sum of months", "average of months"], "births: sum of months 2024 78; wages: as it is"]);
await cases.same(three, "one month is missing", async () => {
  const [found] = await (await parts())("coarser", year(12), "M", "A", "average");
  return `${found.value === null ? "no value" : "value"}, "${found.code}"`;
}, 'value, "11 of 12 months"');
await cases.same(three, "11 of 12", async () => coarser(year(12), "average"), '2024 6, "11 of 12 months"');
await cases.same(three, "12 of 12", async () => coarser(year(), "average"), "2024 6.5");
await cases.same(three, "10 of 12, a sum", async () => coarser(year(1, 2), "sum"), '2024 75, "10 of 12 months"');
await cases.same(three, "9 of 12 are too few", async () => coarser(year(1, 2, 3), "average"), '2024 null, "missing"');
await cases.same(three, "a secret month counts as missing", async () => coarser([...year(12), { area: "PL", period: "2024-12", breakdowns: {}, value: null, code: "secret" }], "average"), '2024 6, "11 of 12 months"');
await cases.same(three, "the last month", async () => coarser(year(3), "last"), '2024 12, "11 of 12 months"');
await cases.same(three, "without the last month", async () => coarser(year(12), "last"), '2024 null, "missing"');
await cases.same(three, "months to quarters", async () => coarser(year(), "sum", "M", "Q"), "2024-Q1 6; 2024-Q2 15; 2024-Q3 24; 2024-Q4 33");
await cases.same(three, "quarters to years", async () => coarser([1, 2, 3, 4].map((n) => ({ area: "PL", period: `2024-Q${n}`, breakdowns: {}, value: n, code: "" })), "average", "Q", "A"), "2024 2.5");
await cases.same(three, "two areas stay apart", async () => coarser([...year(), ...year().map((v) => ({ ...v, area: "DE", value: 1 }))], "sum"), "2024 78; 2024 12");
await cases.same(three, "the coarsest", async () => (await parts())("coarsest", ["M", "A", "Q"]), "A");
await cases.same(one, "weeks fit into nothing", async () => (await parts())("ways", { ...RATE, frequency: "W" }, "A"), []);
await cases.same(four, "average", async () => (await both()).told("average of months"), "rate: average of months 2024 6.5; wages: as it is");
await cases.same(four, "another way is chosen", async () => {
  const { page, told } = await both();
  await page.getByRole("combobox").selectOption("last");
  return told("last month");
}, "rate: last month 2024 12; wages: as it is");
await cases.end();
