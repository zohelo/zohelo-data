/*
Scenario check of EXPL-044: every view has an address.

Written by the architect before the code. The parts:

  src/explorer/address/address.ts
      export interface View {
        measures: string[];                          the first is the one of the page, /explorer/m/<id>
        areas: string[];                             keys, for example "PL", "TERC:12"
        periods: string[] | { newest: number };      { newest: 10 } follows new data
        breakdowns: Record<string, string[]>;        totals are left out
        rows: string[]; columns: string[];           "area", "period", "measure" or the name of a breakdown, the outer one first
      }
      export function toAddress(view: View): string            the path with its question, for example
          /explorer/m/births?areas=PL,TERC:12&periods=newest:10&in.sex=F,M&rows=area,sex&cols=period&more=wages       ("," and ":" are not turned into %2C and %3A)
          Neighbours in the list of periods are written as "2016..2025". What is as firstChoice() gives it is left out.
      export function fromAddress(id: string, search: string): Partial<View>       what is not named is not there
  src/explorer/table/page.tsx   After "Show", after a part has moved and after a measure was added or removed and shown, the address is the one of the table that is seen (replace: one entry in the history). An
      address opens with its choice and its layout and loads once per measure. When the periods chosen are the newest n, n at least 2, it is "newest:n".
      What no longer exists is left out and named: "1 area no longer exists: TERC:9999", "2 periods no longer exist: ...", "1 measure no longer exists: ...", "1 member no longer exists: ...". When nothing is
      left of a part, it stands as firstChoice() gives it.
*/
import { Cases, mount, once } from "../browser.mjs";
import { explorer, grid, loads, years } from "../explorer.mjs";

const PROVES = ["portal/app/src/explorer/table/page.tsx", "portal/app/src/explorer/address/address.ts"];

const cases = new Cases();
const first = once(() => explorer("table/page", { visit: "/explorer/m/births" }));
const visit = async (address, how = {}) => {
  const screen = await (await first()).again({ visit: address, ...how });
  await grid(screen);
  return screen;
};
const unit = once(() => mount({ entry: 'import { toAddress, fromAddress } from "@/explorer/address/address"; Object.assign(window, { toAddress, fromAddress });' }));

await cases.same("S-EXPL-044-3", 'TERC:9999 => "1 area no longer exists: TERC:9999"', async () => {
  const screen = await visit("/explorer/m/births?areas=PL,TERC:9999,TERC:10&periods=2024..2025&more=gone&in.sex=F,X");
  return [await screen.says("1 area no longer exists: TERC:9999"), await screen.says("1 measure no longer exists: gone"), await screen.says("1 member no longer exists: X"), (await grid(screen)).rows.length, (await loads(screen)).length];
}, [true, true, true, 2, 1]);

await cases.same("S-EXPL-044-4", "10 measures, 380 areas => under 8,000", async () => {
  const screen = await unit();
  return screen.page.evaluate((years) => {
    const view = { measures: Array.from({ length: 10 }, (_, n) => `gus_bdl:P2425:60559${n}:persons_by_place_of_work`), areas: Array.from({ length: 380 }, (_, n) => `TERC:${String(1000 + n)}`), periods: years, breakdowns: { sex: ["F", "M"], age: ["Y0", "Y15"] }, rows: ["area", "sex"], columns: ["measure", "age", "period"] };
    const address = window.toAddress(view);
    const url = new URL(address, "https://data.example.com");
    const back = window.fromAddress(decodeURIComponent(url.pathname.split("/").pop()), url.search);
    const sorted = (o) => JSON.stringify(Object.entries(o).sort(([a], [b]) => (a < b ? -1 : 1)));
    const same = sorted({ ...back, breakdowns: 0 }) === sorted({ ...view, breakdowns: 0 }) && sorted(back.breakdowns) === sorted(view.breakdowns);
    return [url.href.length < 8000 ? "under 8,000" : `${url.href.length} characters`, same];
  }, ["2003", "2004", "2005", "2010", "2024", "2025"]);
}, ["under 8,000", true]);
await cases.end();
