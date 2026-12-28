/*
Scenario check of PORT-028: a short guide in the portal.

Written by the architect before the code. The parts:

  src/guide/words.ts    all words of the page:
                          export interface Part { name: string; address: string; purpose: string; steps: string[]; link: string }
                          export const parts: Part[]      Health /, Explorer /explorer, Topics /topics, Files /sql, SQL /sql
                          export const report             { name: "Report a problem", text, address, link }
                        purpose is one or two sentences, steps are 2 to 5 short ones, link is the text of the link, for example
                        "Open the explorer". The whole part, its heading and its link included, has at most 60 words.
  src/guide/page.tsx    export const page = { address: "/guide", name: "Guide" }   without a field menu. <h1>Guide</h1>, then each part as
                        <section aria-labelledby={id}> with <h2 id={id}>, the purpose, the steps as <ol> and one Link of react-router to
                        its address. The last part has an <a> to the form for problems, and no steps.
  src/shell/Frame.tsx   the Link "Guide" to /guide stands beside <nav aria-label="Pages">, never inside it, in the same line at the end.
                        It has aria-current="page" on /guide. The menu stays as it is.
*/
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { APP, Cases, plain } from "../browser.mjs";
import { FORM, PLACES, at, guide, part } from '../worlds/portal_guide.mjs';

const PROVES = ["portal/app/src/guide/page.tsx", "portal/app/src/guide/words.ts"];

const cases = new Cases();

await cases.same("S-PORT-028-1", "headings", async () => {
  const { page } = await guide();
  return [await page.locator("main h1").allInnerTexts(), (await page.locator("main h2").allInnerTexts()).join(", ")];
}, [["Guide"], "Health, Explorer, Topics, Files, SQL, Report a problem"]);
for (const [name, address] of Object.entries(PLACES)) {
  await cases.same("S-PORT-028-2", `part ${name}: at most 60 words, numbered steps, one link to ${address}`, async () => {
    const box = await part(name);
    const words = plain(await box.innerText()).split(" ").length;
    const steps = await box.getByRole("listitem").count();
    const links = await box.getByRole("link").evaluateAll((all) => all.map((a) => a.getAttribute("href")));
    return [words <= 60 ? "short" : `${words} words`, (await box.locator("ol").count()) === 1 && steps >= 2 && steps <= 5 ? "2 to 5 steps" : `${steps} steps`, links];
  }, ["short", "2 to 5 steps", [address]]);
  await cases.same("S-PORT-028-2", `the link of ${name} opens its place`, async () => {
    const screen = await at("/guide");
    await screen.page.getByRole("region", { name, exact: true }).getByRole("link").click();
    await screen.page.waitForURL((url) => url.pathname === address);
    const missing = await screen.page.getByText(`There is no page ${address}.`).count();
    return [new URL(screen.page.url()).pathname, missing];
  }, [address, 0]);
}
await cases.same("S-PORT-028-1", "where to report a problem", async () => (await part("Report a problem")).getByRole("link").getAttribute("href"), FORM);
for (const visit of ["/explorer", "/", "/sql", "/nothing-here"])
  await cases.same('S-DROP-0-0', `${visit}: link "Guide" outside of the nav "Pages"`, async () => {
    const { page } = await at(visit);
    const link = page.getByRole("link", { name: "Guide", exact: true });
    await link.first().waitFor();
    return [await link.count(), await link.first().getAttribute("href"), await page.getByRole("navigation", { name: "Pages" }).getByRole("link", { name: "Guide" }).count()];
  }, [1, "/guide", 0]);
await cases.same("S-PORT-028-1", "the words stand in words.ts", () => {
  const [page, words] = ["page.tsx", "words.ts"].map((f) => readFileSync(join(APP, "src/guide", f), "utf8"));
  return [/Report a problem|1-problem\.yml/.test(page), words.includes("Report a problem") && words.includes("1-problem.yml")];
}, [false, true]);
await cases.end();
