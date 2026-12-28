/*
Scenario check of EXPL-005: a measure before any value.

Written by the architect before the code. The parts:

  src/explorer/measure/load.ts    loadBlock() of .assembly/agreed/portal/app/src/explorer/measure/load.ts, from GET /api/measures?block=<block>
  src/explorer/measure/About.tsx  export default function About({ line, block, language }): the props are the Line and the Block, language "en"
      (when left out) or "pl". <dl> with eight entries, <dt> and <dd>:
          Definition, Unit, Publisher (a link to block.link), Terms, How often (year, quarter, month, week, day), First period, Last period,
          Areas and breakdowns ("Poland, 16 voivodeships; Sex": the levels with their number, a level with one area by its name; then the
          breakdowns)
      Without a definition: "The publisher gives no definition here" with a link "Read it at the publisher" to block.link.
      Not a KPI: "Not a checked KPI. The publisher calls it: <name_pl>".
  src/explorer/list/page.tsx      A click on the name of a measure opens it below its line, in <section aria-label="<name>">; a second
      click closes it. Only one is open. The address gets open=<id>, so it can be sent. The name is a button with aria-expanded; the link "Open"
      stays. No other request than /api/measures.
      Not readable: <Message what="The measure could not be loaded." onRetry> in this place; the list stays.
*/
import { BROKEN, Cases } from "../browser.mjs";
import { lake } from "../explorer.mjs";
import { click, first } from '../worlds/explorer_about.mjs';

const PROVES = ["portal/app/src/explorer/measure/load.ts", "portal/app/src/explorer/list/page.tsx", "portal/app/src/explorer/measure/About.tsx"];

const cases = new Cases();

await cases.same("S-EXPL-005-1", "it cannot be read: the list stays", async () => {
  const screen = await (await first()).again({ files: { ...lake(), "06_published/portal/v1/blocks/wages.json": BROKEN } });
  await click(screen, "wages");
  return [await screen.says("The measure could not be loaded."), await screen.page.getByRole("button", { name: "Births", exact: true }).count()];
}, [true, 1]);
await cases.end();
