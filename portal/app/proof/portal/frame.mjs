/*
Scenario check of PORT-001: the portal finds its pages by itself.

Written by the architect before the code. The parts:

  src/shell/pages.ts    the names of .assembly/agreed/portal/app/src/shell/pages.ts. It finds every src/<folder>/page.tsx, also in
                        a folder below a folder, with import.meta.glob("../**\/page.tsx", { eager: true }) (without the backslash).
                        Each states   export const page = { address: "/files", name: "Files", menu: 3 }
                        and has its component as default. One page is not found but written down here, because its files stay
                        where they are: the workspace of today, src/pages/Home.tsx, as { address: "/sql", name: "SQL", menu: 4,
                        folder: "pages" }.
                        Two pages with one address: the module throws   /files in files and in old   (folders by the alphabet),
                        so the page stays empty and this check, which runs for every change of the portal, is red.
                        mainPlaces are the first four of the menu.
  src/shell/Frame.tsx   the default component, without props, inside the router of main.tsx. It shows <nav aria-label="Pages"> with
                        one link per page of the menu, the open one with aria-current="page", and below it one <main> with the page in it,
                        also with the page of an unknown address. A page that
                        is not in the menu has no link. An address that no page has:   There is no page /abc.   and links to
                        mainPlaces. As long as no page has the address /, it leads to the first page of the menu.
  src/main.tsx          shows Frame where it shows Home today. Everything around it stays: the saved queries, the tabs.
*/
import { Cases, mount, once, portal } from "../browser.mjs";

const PROVES = ["portal/app/src/*"];

const page = (address, name, menu) => `
  export const page = { address: "${address}", name: "${name}"${menu ? `, menu: ${menu}` : ""} };
  export default () => <h1>{"This is ${name}"}</h1>;`;
const PAGES = {
  "pages/Home.tsx": `export default () => <h1>The workspace</h1>;`,
  "zoo/list/page.tsx": page("/explorer", "Explorer", 2),
  "files/page.tsx": page("/files", "Files", 3),
  "health/page.tsx": page("/", "Health", 1),
  "one/page.tsx": page("/one/:name", "One"),
  "last/page.tsx": page("/last", "Last", 9),
};
const entry = `
  import { createRoot } from "react-dom/client";
  import { BrowserRouter } from "react-router";
  import Frame from "@/shell/Frame";
  createRoot(document.getElementById("root")!).render(<BrowserRouter><Frame /></BrowserRouter>);`;

const cases = new Cases();
const frame = once(() => mount({ entry, extra: PAGES }));
const at = async (visit) => (await frame()).again({ visit });
const menu = (screen) => screen.page.getByRole("navigation", { name: "Pages" }).getByRole("link").allInnerTexts();
const heading = async (screen) => screen.page.getByRole("heading", { level: 1 }).innerText();

await cases.same("S-PORT-001-1", "/sql => page SQL", async () => heading(await at("/sql")), "The workspace");
await cases.same(
  "S-PORT-001-1",
  '/sql => page SQL, menu entry "SQL"',
  async () => {
    const screen = await at("/sql");
    const link = screen.page.getByRole("navigation", { name: "Pages" }).locator('[aria-current="page"]');
    return { menu: await menu(screen), open: await link.innerText(), leads: await link.getAttribute("href") };
  },
  { menu: ["Health", "Explorer", "Files", "SQL", "Last"], open: "SQL", leads: "/sql" }
);
await cases.same("S-PORT-001-1", "every page stands in <main>, an unknown address too", async () => [await (await at("/files")).page.locator("main h1").count(), await (await at("/abc")).page.locator("main").count()], [1, 1]);
await cases.same("S-PORT-001-1", "a page in a folder below a folder", async () => heading(await at("/explorer")), "This is Explorer");
await cases.same("S-PORT-001-1", "a page with a name in its address", async () => heading(await at("/one/nbp")), "This is One");
await cases.same(
  "S-PORT-001-1",
  "a click in the menu opens the page without loading the portal again",
  async () => {
    const screen = await at("/");
    const before = await heading(screen);
    await screen.page.evaluate(() => (window.same = true));
    await screen.page.getByRole("link", { name: "Files" }).click();
    await screen.page.getByText("This is Files").waitFor().catch(() => undefined); // the page is loaded after the click
    return [before, await heading(screen), new URL(screen.page.url()).pathname, await screen.page.evaluate(() => window.same)];
  },
  ["This is Health", "This is Files", "/files", true]
);
await cases.same(
  "S-PORT-001-1",
  "no page at / yet: the first page of the menu",
  async () => {
    const { "health/page.tsx": _, ...rest } = PAGES;
    return heading(await mount({ entry, extra: rest }));
  },
  "This is Explorer"
);
await cases.same(
  "S-PORT-001-2",
  "/files twice => failed: /files in files and in old",
  async () => (await mount({ entry, extra: { ...PAGES, "old/page.tsx": page("/files", "Old files") } })).errors.map((e) => `failed: ${e}`),
  ["failed: /files in files and in old"]
);
await cases.same(
  "S-PORT-001-2",
  "/sql, which the workspace has already",
  async () => (await mount({ entry, extra: { ...PAGES, "sql/page.tsx": page("/sql", "SQL") } })).errors,
  ["/sql in pages and in sql"]
);
await cases.same(
  "S-PORT-001-3",
  '/abc => "There is no page /abc." with 4 links',
  async () => {
    const screen = await at("/abc");
    const says = await screen.says("There is no page /abc.");
    const links = await screen.page.getByRole("link").allInnerTexts();
    return { says, links: links.slice(5), errors: screen.errors };
  },
  { says: true, links: ["Health", "Explorer", "Files", "SQL"], errors: [] }
);

/** The portal as it is, with three queries that were saved before. */
const real = once(async () => {
  const first = await portal({ visit: "/sql" });
  await first.page.getByRole("button", { name: "New tab" }).waitFor({ timeout: 60000 });
  await first.page.evaluate(
    () =>
      new Promise((done, broke) => {
        const asked = indexedDB.open("duck-ui-persistence");
        asked.onerror = () => broke(asked.error);
        asked.onsuccess = () => {
          const work = asked.result.transaction("saved_queries", "readwrite");
          for (const n of [1, 2, 3])
            work.objectStore("saved_queries").put({ id: `q${n}`, profile_id: "before", name: `Query number ${n}`, sql_text: `select ${n}`, description: null, tags: null, folder: "default", created_at: "2026-12-01T10:00:00Z", updated_at: "2026-12-01T10:00:00Z" });
          work.oncomplete = () => (asked.result.close(), done());
        };
      })
  );
  await first.page.reload();
  await first.page.getByRole("button", { name: "New tab" }).waitFor({ timeout: 60000 });
  return first;
});
await cases.same("S-PORT-001-4", "the workspace opens at /sql and the frame has it in the menu", async () => {
  const screen = await real();
  const link = screen.page.getByRole("navigation", { name: "Pages" }).getByRole("link", { name: "SQL", exact: true });
  return [new URL(screen.page.url()).pathname, await link.getAttribute("aria-current")];
}, ["/sql", "page"]);
await cases.same("S-PORT-001-4", "3 saved queries => 3 saved queries", async () => {
  const screen = await real();
  const path = new URL(screen.page.url()).pathname;
  await screen.page.getByRole("button", { name: "Saved Queries" }).click();
  await screen.page.getByText("Query number 1").waitFor();
  const count = await screen.page.getByText(/^Query number \d$/).count();
  await screen.page.getByText("Query number 2").click();
  await screen.page.keyboard.press("Escape");
  return `${path}: ${count} saved queries, tabs ${(await screen.page.getByRole("tab").allInnerTexts()).filter((t) => /Home|Query number/.test(t)).join(", ")}`;
}, "/sql: 3 saved queries, tabs Home, Query number 2");

await cases.end();
