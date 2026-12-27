/*
Scenario check of PORT-023: the server of the portal gives the list of everything and the files of the explorer.

Written by the architect before the code. functions/api/catalogue.js has the name of
.assembly/agreed/portal/app/functions/api/catalogue.js. It answers the file 06_published/portal/v1/catalogue.json of
env.LAKEHOUSE as it is, with content-type application/json and cache-control no-store. When it is missing or the storage
does not answer: status 503 with { "error": "The list could not be read." }.

functions/api/measures.js has the name of .assembly/agreed/portal/app/functions/api/measures.js. /api/measures answers
06_published/portal/v1/measures.json in the same way, with the same 503. /api/measures?block=<name> answers
06_published/portal/v1/blocks/<name>.json in the same way. A name with other signs than letters a to z and A to Z, digits,
"_", "-", "." and ":", or an empty one, asks nothing of the storage; it and a block that is not there give status 404
with { "error": "There is no such block." }. A storage that does not answer gives the 503.
*/
import { BROKEN, Cases, ask } from "../browser.mjs";

const PROVES = ["portal/app/functions/api/catalogue.js", "portal/app/functions/api/measures.js"];
const FILE = "06_published/portal/v1/catalogue.json";
const MEASURES = "06_published/portal/v1/measures.json";
const BLOCK = "06_published/portal/v1/blocks/gus_bdl:P2425.a-1.json";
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

const measures = async (question, files) => {
  const read = [];
  const answer = await ask(`/api/measures${question}`, { files }, {}, read);
  return { answer, read: read.join() };
};
for (const [words, question, file] of [
  ["/api/measures", "", MEASURES],
  ["/api/measures?block=gus_bdl:P2425.a-1", "?block=gus_bdl:P2425.a-1", BLOCK],
  ["the same name with its sign : written as %3A", "?block=gus_bdl%3AP2425.a-1", BLOCK],
])
  await cases.same("S-PORT-023-3", `${words} => 200, the same file`, async () => {
    const { answer, read } = await measures(question, { [MEASURES]: LIST, [BLOCK]: LIST, [file]: `${LIST} ` });
    const same = (await answer.text()) === `${LIST} ` && read === file;
    return [`${answer.status}, ${same ? "the same file" : read}`, answer.headers.get("content-type"), answer.headers.get("cache-control")];
  }, ["200, the same file", "application/json", "no-store"]);
await cases.same("S-PORT-023-4", "?block=no_such => 404", async () => {
  const { answer } = await measures("?block=no_such", { [MEASURES]: LIST });
  return [answer.status, await answer.json()];
}, [404, { error: "There is no such block." }]);
for (const name of ["..%2Fmeasures", "a%20b", "%C5%82", ""])
  await cases.same("S-PORT-023-4", `?block=${name} asks nothing of the storage`, async () => {
    const { answer, read } = await measures(`?block=${name}`, { [MEASURES]: LIST });
    return [answer.status, await answer.json(), read];
  }, [404, { error: "There is no such block." }, ""]);
for (const [words, question, files] of [
  ["measures.json is missing", "", {}],
  ["the storage does not answer for the list", "", { [MEASURES]: BROKEN }],
  ["the storage does not answer for a block", "?block=gus_bdl:P2425.a-1", { [BLOCK]: BROKEN }],
])
  await cases.same("S-PORT-023-5", `${words} => 503`, async () => {
    const { answer } = await measures(question, files);
    return [answer.status, await answer.json()];
  }, [503, { error: "The list could not be read." }]);
await cases.end();
