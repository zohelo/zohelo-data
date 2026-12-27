/*
Scenario check of PORT-002: the parts that every screen shares.

Written by the architect before the code. The names are in .assembly/agreed/portal/app/src/shell/. The parts:

  StateMark.tsx   a word, a shape and a colour. Words: Good, Late, Failed, On hold, Not known. The shape is an
                  <svg aria-hidden="true" data-shape="..."> with circle, triangle, square, bar or ring, and each is drawn
                  differently. Colours as in the picture screens/health.png: green, amber, red, and grey for the last two; the
                  word has the colour too. With since="24 Dec":   Late since 24 Dec
  Message.tsx     role="alert" with three sentences:   <what> Your data is safe. Try again.   The technical text stands in
                  <details> behind the word "Details" and is closed at first. With onRetry there is also a button "Try again".
                  With empty: only the sentence `what`, without role="alert".
  Waiting.tsx     role="status". Until 1 second it is empty; then it shows `what`. From 10 seconds it also shows
                  "40 percent" when progress is 0.4, and the button "Stop" when onStop is given.
  words.ts        the texts of the three above, each once, as one constant `words`.

Text has a contrast of at least 4.5 to 1 in light and in dark (class "dark" on the root of the page;
Tailwind's own `dark:` follows the computer and not that class until index.css says
`@custom-variant dark (&:where(.dark, .dark *));`).
*/
import { Cases, mount, once, plain } from "../browser.mjs";

const PROVES = ["portal/app/src/shell/*", "portal/app/src/index.css"];

const NOW = "2026-12-27T10:00:00+01:00";
const start = (body) => `
  import { createRoot } from "react-dom/client";
  import StateMark from "@/shell/StateMark";
  import Message from "@/shell/Message";
  import Waiting from "@/shell/Waiting";
  createRoot(document.getElementById("root")!).render(<>${body}</>);`;

const cases = new Cases();
const all = once(() =>
  mount({
    now: NOW,
    // The real parts are judged here, never the stand-ins of other checks.
    standIns: { "shell/StateMark.tsx": undefined, "shell/Message.tsx": undefined, "shell/Waiting.tsx": undefined },
    stopped: true,
    entry: start(`
      {(["good", "late", "failed", "hold", "unknown"] as const).map((s) => <p key={s} id={s}><StateMark state={s} /></p>)}
      <p id="since"><StateMark state="late" since="24 Dec" /></p>
      <div id="message"><Message what="The list could not be loaded." details="HTTP 503" onRetry={() => { document.title = "asked again"; }} /></div>
      <div id="empty"><Message what="No run yet." empty /></div>
      <div id="far"><Waiting what="Loading the list" progress={0.4} /></div>
      <div id="stop"><Waiting what="Loading the values" onStop={() => { document.title = "stopped"; }} /></div>`),
  })
);
const read = async (id) => plain(await (await all()).page.locator(`#${id}`).innerText());

/** The state of a mark: word, shape and the hue of its colour, and whether word and shape have the same colour. */
const mark = async (id) =>
  (await all()).page.locator(`#${id}`).evaluate((place) => {
    const hue = (colour) => {
      const pen = Object.assign(document.createElement("canvas"), { width: 1, height: 1 }).getContext("2d", { willReadFrequently: true });
      pen.fillStyle = colour;
      pen.fillRect(0, 0, 1, 1);
      const [r, g, b] = pen.getImageData(0, 0, 1, 1).data;
      const [top, low] = [Math.max(r, g, b), Math.min(r, g, b)];
      if (top - low < 45) return "grey";
      const at = top === r ? ((g - b) / (top - low)) * 60 : top === g ? 120 + ((b - r) / (top - low)) * 60 : 240 + ((r - g) / (top - low)) * 60;
      return at < 18 || at > 340 ? "red" : at < 55 ? "amber" : at > 85 && at < 185 ? "green" : `hue ${Math.round(at)}`;
    };
    const shape = place.querySelector("svg[data-shape]");
    const text = [...place.querySelectorAll("*")].findLast((e) => [...e.childNodes].some((n) => n.nodeType === 3 && n.data.trim()));
    return { word: place.innerText.trim(), shape: shape?.dataset.shape, colour: [hue(getComputedStyle(text).color), hue(getComputedStyle(shape).color)], drawn: shape?.innerHTML };
  });

for (const [id, result] of [
  ["late", 'word "Late", triangle, amber'],
  ["good", 'word "Good", circle, green'],
  ["failed", 'word "Failed", square, red'],
  ["hold", 'word "On hold", bar, grey'],
  ["unknown", 'word "Not known", ring, grey'],
])
  await cases.same("S-PORT-002-1", `${id} => ${result}`, async () => {
    const { word, shape, colour } = await mark(id);
    return `word "${word}", ${shape}, ${[...new Set(colour)].join(" and ")}`;
  }, result);
await cases.same("S-PORT-002-1", "five different drawings", async () => new Set(await Promise.all(["good", "late", "failed", "hold", "unknown"].map(async (s) => (await mark(s)).drawn))).size, 5);
await cases.same("S-PORT-002-1", "with the day since when", () => read("since"), "Late since 24 Dec");

await cases.same("S-PORT-002-2", 'HTTP 503 => "The list could not be loaded. Your data is safe. Try again." and Details: HTTP 503', async () => {
  const place = (await all()).page.locator("#message").getByRole("alert");
  const closed = plain(await place.innerText());
  await place.getByText("Details", { exact: true }).click();
  return { closed, opened: (await place.innerText()).includes("HTTP 503") };
}, { closed: "The list could not be loaded. Your data is safe. Try again. Details Try again", opened: true });
await cases.same("S-PORT-002-2", "the button asks again", async () => {
  const { page } = await all();
  await page.locator("#message").getByRole("button", { name: "Try again" }).click();
  return page.title();
}, "asked again");
await cases.same("S-PORT-002-2", "nothing to show is no alert", async () => [await read("empty"), await (await all()).page.locator("#empty").getByRole("alert").count()], ["No run yet.", 0]);

await cases.same("S-PORT-002-3", "1.2 s => waiting view from 1.0 s", async () => {
  const { clock, page } = await all();
  const before = [await read("far")];
  await clock.runFor(900);
  before.push(await read("far"));
  await clock.runFor(200);
  return { before, after: await read("far"), announced: await page.locator("#far").getByRole("status").count() };
}, { before: ["", ""], after: "Loading the list", announced: 1 });
await cases.same("S-PORT-002-4", 'just before 10 s neither progress nor "Stop"', async () => {
  await (await all()).clock.runFor(8700);
  return [await read("far"), await read("stop")];
}, ["Loading the list", "Loading the values"]);
await cases.same("S-PORT-002-4", '12 s => progress and "Stop" from 10 s', async () => {
  const { clock, page } = await all();
  await clock.runFor(400);
  const found = [await read("far"), (await read("stop")).replace(/\s*Stop$/, ", then Stop")];
  await page.locator("#stop").getByRole("button", { name: "Stop" }).click();
  return [...found, await page.title()];
}, ["Loading the list 40 percent", "Loading the values, then Stop", "stopped"]);

/** The lowest contrast between a text and what is behind it; "4.5 or more" when it is good. */
const lowest = async (dark) =>
  (await all()).page.evaluate((dark) => {
    document.documentElement.classList.toggle("dark", dark);
    const pen = Object.assign(document.createElement("canvas"), { width: 1, height: 1 }).getContext("2d", { willReadFrequently: true });
    const light = (colours) => {
      pen.clearRect(0, 0, 1, 1);
      for (const c of colours) {
        pen.fillStyle = c;
        pen.fillRect(0, 0, 1, 1);
      }
      const [r, g, b] = [...pen.getImageData(0, 0, 1, 1).data].map((v) => (v / 255 <= 0.04045 ? v / 255 / 12.92 : ((v / 255 + 0.055) / 1.055) ** 2.4));
      return 0.2126 * r + 0.7152 * g + 0.0722 * b;
    };
    let least = { ratio: 99 };
    let texts = 0;
    for (const e of document.querySelectorAll("#root *")) {
      if (![...e.childNodes].some((n) => n.nodeType === 3 && n.data.trim()) || !e.checkVisibility()) continue;
      texts += 1;
      const behind = [];
      for (let p = e; p; p = p.parentElement) behind.unshift(getComputedStyle(p).backgroundColor);
      const [a, b] = [light(["white", ...behind]), light(["white", ...behind, getComputedStyle(e).color])].sort((x, y) => y - x);
      const ratio = (a + 0.05) / (b + 0.05);
      if (ratio < least.ratio) least = { ratio, text: e.textContent.trim() };
    }
    return texts < 12 ? `only ${texts} texts` : least.ratio >= 4.5 ? "4.5 or more" : `${least.ratio.toFixed(2)}: ${least.text}`;
  }, dark);
await cases.same("S-PORT-002-5", "all parts in light => lowest value 4.5 or more", async () => `lowest value ${await lowest(false)}`, "lowest value 4.5 or more");
await cases.same("S-PORT-002-5", "all parts in dark", async () => `lowest value ${await lowest(true)}`, "lowest value 4.5 or more");

await cases.end();
