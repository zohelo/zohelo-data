/*
Scenario check of EXPL-039: compare publishers. Approved picture: screens/compare.png.

Written by the architect before the code. The parts:

  src/explorer/compare/difference.ts   export function difference(first: number | null, other: number | null): string: other minus first with the most decimals of the two, so that
      37.49 and 37.6 give "+0.11"; a plus or a minus (the sign "−") before it, "0" without a sign when they are equal; "" when one is missing.
  src/explorer/compare/page.tsx        page = { address: "/explorer/compare/:id", name: "Compare publishers" }, not in the menu, inside <Frame>. The publishers are those of `keys` of the line, in their order. Each is
      read by its own readValues({ measure: <measure key>, areas, periods }): Poland, or the first area, and the newest 10 periods; its block is that of the line whose id is this measure key.
      h1            "2 publishers side by side";  below it the name, area, how often and unit
      <table>       a row for each period, the newest first; columns: the publisher that is shown first, then for each other one its values and "Difference" against the first
      part          <section aria-label="Definitions"> with one <article aria-label="<publisher>"> each: the definition and the link "Publisher's definition"
      One publisher only: "Only one publisher gives this." and the link "Back to the table"; no value is read.
      One that cannot be read: "Eurostat could not be read" with the button "Try again"; its column and its difference are not there, the others are shown.
      None can be read: <Message what="The values could not be loaded." onRetry>.
  src/explorer/table/page.tsx          the link "Compare" to this address, only for a measure with more than one publisher.
*/
import { barriers, Cases, plain } from "../browser.mjs";
import { grid } from "../explorer.mjs";
import { definitions, values, visit } from '../worlds/explorer_compare.mjs';

const PROVES = ["portal/app/src/explorer/compare/page.tsx", "portal/app/src/explorer/compare/difference.ts", "portal/app/src/explorer/table/page.tsx"];

const cases = new Cases();

await cases.same("S-EXPL-039-1", "37.49 and 37.60 million => difference 0.11 million, 2 definitions", async () => {
  const screen = await visit();
  const { head, rows } = await grid(screen);
  const cards = (await definitions(screen).allInnerTexts()).map(plain);
  const shown = rows.slice(0, 2).map((r) => [...r.heads, ...r.cells]);
  return [shown, rows.length, head.at(-1).slice(1).map((h) => ["GUS", "Eurostat", "Difference"].find((w) => h.startsWith(w))), `${cards.length} definitions`, cards[0].includes("Residents on 31 December."), cards[1].includes("Residents on 1 January."), await screen.says("million")];
}, [[["2025", "37.49", "37.6", "+0.11"], ["2024", "37.5", "37.5", "0"]], 10, ["GUS", "Eurostat", "Difference"], "2 definitions", true, true, true]);

await cases.same("S-EXPL-039-3", 'Eurostat: 503 => GUS shown, "Eurostat could not be read"', async () => {
  const screen = await visit("population", { values, failed: ["eurostat:POP"] });
  const { rows } = await grid(screen);
  return [await screen.says("Eurostat could not be read"), rows[0].cells];
}, [true, ["37.49"]]);
await cases.same("S-EXPL-039-3", "nobody can be read", async () => (await visit("population", { failed: ["eurostat:POP", "gus:POP"] })).says("The values could not be loaded."), true);
await cases.same("S-EXPL-039-1", "everyone can use it: no barrier that a script finds", async () => {
  const screen = await visit();
  await grid(screen);
  return barriers(screen, 360);
}, []);
await cases.end();
