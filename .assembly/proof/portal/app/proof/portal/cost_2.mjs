/*
Scenario check of PORT-051: the page with storage and cost.

Written by the architect before the code. The parts:

  functions/api/cost.js       onRequestGet({ env }): the content of the newest file _control/cost/<month>.json, found by listing
                              _control/cost/ in env.LAKEHOUSE (names: .assembly/agreed/ops/cost/report.py), with its month.
                              No file yet: 404. It cannot be read: 503.
  src/health/cost/page.tsx    page = { address: "/health/cost", name: "Storage and cost" }, not in the menu.
      h1                      December cost 1.95 USD, 0.15 more than in November    from cost_usd of the report and of "before"
                              December cost 1.60 USD, 0.20 less than in November
                              December cost 1.80 USD, the same as in November
                              December cost 1.95 USD. No earlier month              "before" is the text "No earlier month"
      parts                   <section aria-label="...">:
        What it was spent on  a table, columns This month, Month before, Forecast. Rows: Storage (140 GB), Requests (412,300),
                              Computing (61 hours, from "minutes"), Cost (1.95 USD, forecast from forecast_usd). An empty
                              cell where there is no number.
        Who used the most requests   the causes of "by_cause", the largest first, with number and share in whole percent
        Our count and theirs  both numbers, or, when requests_cloudflare is missing or null:
                              The numbers of the provider could not be read.
                              Every text of "notes" stands there too.
      no file                 No report yet
      not readable            <Message what="The report could not be read." ...> with "Try again"
*/
import { Cases, mount, once, plain } from "../browser.mjs";

const PROVES = ["portal/app/src/health/cost/page.tsx", "portal/app/functions/api/cost.js", "portal/app/src/health/cost/*"];

const numbers = (cost, more = {}) => ({ storage_gb: 140, requests: 412300, requests_cloudflare: 420000, minutes: 3660, by_cause: { "Loading of files": 121000, "Build of tables": 250000, "Clean-up": 41300 }, cost_usd: cost, ...more });
const report = (cost, before, more = {}) => ({ ...numbers(cost), storage_usd: cost, forecast_usd: 2, notes: [], before, ...more });
const december = "_control/cost/2026-12.json";
const files = { "_control/cost/2026-11.json": report(99, "No earlier month"), [december]: report(1.95, numbers(1.8, { storage_gb: 130, requests: 380000, minutes: 3600 })) };

const cases = new Cases();
const first = once(() => mount({ page: "src/health/cost/page.tsx", visit: "/health/cost", files }));
const visit = async (more) => (await first()).again({ files: { ...files, ...more } });
const part = async (screen, name) => plain(await screen.page.getByRole("region", { name, exact: true }).innerText());

const line = "The numbers of the provider could not be read.";
await cases.same("S-PORT-051-3", `theirs missing => "The numbers of the provider could not be read."`, async () => {
  const text = await part(await visit({ [december]: report(1.95, "No earlier month", { requests_cloudflare: null }) }), "Our count and theirs");
  return [text.includes(line), text.includes("412,300")];
}, [true, true]);
await cases.same("S-PORT-051-3", "both are there, with the note", async () => {
  const text = await part(await visit({ [december]: report(1.95, "No earlier month", { requests: 410000, requests_cloudflare: 470000, notes: ["our count is 13 percent lower"] }) }), "Our count and theirs");
  return [text.includes(line), ["410,000", "470,000", "our count is 13 percent lower"].filter((w) => !text.includes(w))];
}, [false, []]);

await cases.end();
