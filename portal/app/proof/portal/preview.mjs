/*
Scenario check of PORT-006: the preview of a table says that it is a preview.

Written by the architect before the code. "Query as SELECT" opens a query; its first line is a comment that says how much
of the table the owner sees. The parts:

  src/lib/sqlTableActions.ts                        selectAllFromRelation(relation, total?) => the text of the query
      -- First 100 of 18,000,000 rows               total above 100 (commas between thousands, in every browser)
      -- All 40 rows                                total from 0 to 100
      -- First 100 rows, total not known            total missing or null
      SELECT * FROM <relation> LIMIT 100;           the second line, as today
  src/services/lakehouse/sqlReferenceResolver.ts    publishedRowCount(relation, tables) => number | null
      relation is the quoted name that TableActions gets, "layer"."table"; tables is a list of
      { layer, table_name, row_count? }, such as manifest.datasets of a release.
      null when the list has no such table or its number is not written. A number is never guessed.
  src/components/explorer/TableActions.tsx          hands the number over to the query it opens. The list is
      manifest.datasets of all releases in lakehouseRelease of the store (its manifest, or those in releases when there
      are any). A table that is not in it, such as one the owner made, says that its total is not known.
*/
import { existsSync, readFileSync } from 'node:fs';
import { register } from 'node:module';

const PROVES = ['portal/app/src/*'];

const APP = new URL('../../', import.meta.url);

/** Imports are written as in the app: "@/lib/name", without the ending of the file. */
const hooks = `
import { existsSync } from 'node:fs';
const source = ${JSON.stringify(new URL('src/', APP).href)};
export async function resolve(name, context, next) {
  const base = name.startsWith('@/') ? new URL(name.slice(2), source).href : name.startsWith('.') ? new URL(name, context.parentURL).href : null;
  for (const ending of base ? ['.ts', '.tsx', '/index.ts'] : [])
    if (existsSync(new URL(base + ending))) return { url: base + ending, shortCircuit: true };
  return next(name, context);
}`;
register(`data:text/javascript,${encodeURIComponent(hooks)}`);

const load = async (path) => {
  try {
    return await import(new URL(path, APP).href);
  } catch (error) {
    return { broken: error.message };
  }
};
const actions = await load('src/lib/sqlTableActions.ts');
const resolver = await load('src/services/lakehouse/sqlReferenceResolver.ts');
const button = new URL('src/components/explorer/TableActions.tsx', APP);
const text = existsSync(button) ? readFileSync(button, 'utf8') : '';

const RELATION = '"04_gold"."observations"';
const SELECT = 'SELECT * FROM "04_gold"."observations" LIMIT 100;';
const opened = (...total) => (actions.broken ? `broken: ${actions.broken}` : actions.selectAllFromRelation(RELATION, ...total));
const TABLES = [
  { layer: '04_gold', table_name: 'observations', row_count: 18000000 },
  { layer: '04_gold', table_name: 'dim_day' },
  { layer: '02_bronze', table_name: 'nbp', row_count: 40 },
  { layer: '02_bronze', table_name: 'empty', row_count: 0 },
];
const counted = (relation, tables = TABLES) => (resolver.publishedRowCount ? resolver.publishedRowCount(relation, tables) : 'publishedRowCount missing');
const handsOver = /selectAllFromRelation\(\s*relation\s*,/.test(text) && /publishedRowCount\(\s*relation\s*,/.test(text);

const cases = [
  ['S-PORT-006-1 18,000,000 rows => 100 rows, "First 100 of 18,000,000 rows"', opened(18000000), `-- First 100 of 18,000,000 rows\n${SELECT}`],
  ['S-PORT-006-1 101 rows', opened(101), `-- First 100 of 101 rows\n${SELECT}`],
  ['S-PORT-006-1 the number of a table of the release', counted(RELATION), 18000000],
  ['S-PORT-006-1 the button hands the number over', handsOver, true],
  ['S-PORT-006-2 40 rows => "All 40 rows"', opened(40), `-- All 40 rows\n${SELECT}`],
  ['S-PORT-006-2 100 rows', opened(100), `-- All 100 rows\n${SELECT}`],
  ['S-PORT-006-2 no rows', opened(0), `-- All 0 rows\n${SELECT}`],
  ['S-PORT-006-2 the number of a table of another layer', counted('"02_bronze"."nbp"'), 40],
  ['S-PORT-006-2 the number of an empty table', counted('"02_bronze"."empty"'), 0],
  ['S-PORT-006-3 no count => "First 100 rows, total not known"', opened(), `-- First 100 rows, total not known\n${SELECT}`],
  ['S-PORT-006-3 the number is null', opened(null), `-- First 100 rows, total not known\n${SELECT}`],
  ['S-PORT-006-3 a table whose number is not written', counted('"04_gold"."dim_day"'), null],
  ['S-PORT-006-3 a table that is not in the list', counted('"main"."observations"'), null],
  ['S-PORT-006-3 an empty list', counted(RELATION, []), null],
];

let failed = 0;
for (const [name, found, expected] of cases) {
  const right = found === expected;
  if (!right) failed += 1;
  console.log(`${right ? 'ok' : 'FAILED'} ${name}`);
  if (!right) console.log(`  expected ${JSON.stringify(expected)}, found ${JSON.stringify(found)}`);
}
console.log(`${cases.length} cases, ${failed} failed`);
process.exitCode = failed ? 1 : 0;
