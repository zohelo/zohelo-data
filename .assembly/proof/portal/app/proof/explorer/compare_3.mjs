/*
Scenario check of EXPL-040: compare publishers. Approved picture: screens/compare.png.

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
import { Cases } from "../browser.mjs";
import { grid, loads, soon } from "../explorer.mjs";
import { table, visit } from '../worlds/explorer_compare.mjs';

const PROVES = ["portal/app/src/explorer/table/page.tsx", "portal/app/src/explorer/compare/page.tsx", "portal/app/src/explorer/compare/difference.ts"];

const cases = new Cases();

await cases.same("S-EXPL-040-1", "one click from the table", async () => {
  const screen = await table();
  await screen.page.getByRole("link", { name: "Compare" }).click();
  return soon(async () => new URL(screen.page.url()).pathname, "/explorer/compare/population");
}, "/explorer/compare/population");

await cases.same("S-EXPL-040-2", '1 publisher => "Only one publisher gives this."', async () => {
  const wages = await (await table()).again({ visit: "/explorer/m/wages" });
  await grid(wages);
  const screen = await visit("wages");
  return [await wages.page.getByRole("link", { name: "Compare" }).count(), await screen.says("Only one publisher gives this."), (await loads(screen)).length];
}, [0, true, 0]);

await cases.end();
