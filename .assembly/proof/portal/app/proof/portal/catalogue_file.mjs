/*
Scenario check of PORT-023: the server of the portal gives the list of everything.

Written by the architect before the code. functions/api/catalogue.js has the name of
.assembly/agreed/portal/app/functions/api/catalogue.js. It answers the file 06_published/portal/v1/catalogue.json of
env.LAKEHOUSE as it is, with content-type application/json and cache-control no-store. When it is missing or the storage
does not answer: status 503 with { "error": "The list could not be read." }.
*/
import { BROKEN, Cases, ask } from "../browser.mjs";

const PROVES = ["portal/app/functions/api/catalogue.js"];
const FILE = "06_published/portal/v1/catalogue.json";
const LIST = '{"made":"2026-12-27T03:42:00Z","entries":[{"kind":"kpi","name":"wages","name_pl":"Płaca"}],"steps":[]}';

const cases = new Cases();
await cases.same("S-PORT-023-1", "/api/catalogue => 200, the same file", async () => {
  const read = [];
  const answer = await ask("/api/catalogue", { files: { [FILE]: LIST } }, {}, read);
  const same = (await answer.text()) === LIST && read.join() === FILE;
  return [`${answer.status}, ${same ? "the same file" : read.join()}`, answer.headers.get("content-type"), answer.headers.get("cache-control")];
}, ["200, the same file", "application/json", "no-store"]);
for (const [words, content] of [["missing file", undefined], ["the storage does not answer", BROKEN]])
  await cases.same("S-PORT-023-2", `${words} => 503`, async () => {
    const answer = await ask("/api/catalogue", { files: { [FILE]: content } });
    return [answer.status, await answer.json()];
  }, [503, { error: "The list could not be read." }]);
await cases.end();
