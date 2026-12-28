/*
Scenario check of PORT-057: a short guide in the portal.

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
import { Cases, barriers } from "../browser.mjs";
import { at, guide } from '../worlds/portal_guide.mjs';

const PROVES = ["portal/app/src/shell/Frame.tsx"];

const cases = new Cases();

for (const visit of ["/explorer", "/", "/sql", "/nothing-here"])
  await cases.same("S-PORT-057-3", `${visit}: link "Guide" outside of the nav "Pages"`, async () => {
    const { page } = await at(visit);
    const link = page.getByRole("link", { name: "Guide", exact: true });
    await link.first().waitFor();
    return [await link.count(), await link.first().getAttribute("href"), await page.getByRole("navigation", { name: "Pages" }).getByRole("link", { name: "Guide" }).count()];
  }, [1, "/guide", 0]);
await cases.same("S-PORT-057-3", "the open page is marked", async () => (await guide()).page.getByRole("link", { name: "Guide", exact: true }).getAttribute("aria-current"), "page");
await cases.same("S-PORT-057-3", "axe-core on /guide, also at 390 pixels", async () => barriers(await at("/guide"), 390), []);
await cases.end();
