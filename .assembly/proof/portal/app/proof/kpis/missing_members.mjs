/*
Scenario check of KPI-004: a total says what is missing.

Written by the architect before the code. The function is agreed in .assembly/agreed/portal/app/src/kpis/missingMembers.ts:

  missingMembers(present, all)     present: members with a value that may be shown; all: members of the group
      nothing missing              { shown: true, note: "" }
      up to 20 percent missing     { shown: true, note: "1 of 16 missing" }
      more than 20 percent         { shown: false, reason: "no total: 25 percent missing" }
                                   whole percent, rounded up, so that 20.4 percent does not read as 20
      a group without members      { shown: false, reason: "no total: no members" }

It has no import and no screen. A secret value is not present: the caller does not count it.
*/
const PROVES = ['portal/app/src/kpis/missingMembers.ts'];

const file = new URL('../../src/kpis/missingMembers.ts', import.meta.url);
let count = 0;
let failed = 0;

const total = await import(file.href).then(
  (module) => module.missingMembers,
  (error) => () => ({ broken: error.message }),
);

/** The answer in words: a total with its note, or the reason why there is none. */
function said(present, all) {
  try {
    const answer = total(present, all);
    if (answer.broken) return `broken: ${answer.broken}`;
    return answer.shown === true ? `total, "${answer.note}"` : answer.shown === false ? answer.reason : JSON.stringify(answer);
  } catch (error) {
    return `broken: ${error.message}`;
  }
}

function same(scenario, words, found, expected) {
  count += 1;
  const right = found === expected;
  if (!right) failed += 1;
  console.log(right ? `ok ${scenario} ${words}` : `FAILED ${scenario} ${words}, expected ${expected}, found ${found}`);
}

same('S-KPI-004-1', '15 of 16', said(15, 16), 'total, "1 of 16 missing"');
same('S-KPI-004-1', '16 of 16, nothing to say', said(16, 16), 'total, ""');
same('S-KPI-004-1', '3 of 16 missing, 18.75 percent', said(13, 16), 'total, "3 of 16 missing"');
same('S-KPI-004-1', '20 percent is not more than 20 percent', said(8, 10), 'total, "2 of 10 missing"');
same('S-KPI-004-2', '12 of 16', said(12, 16), 'no total: 25 percent missing');
same('S-KPI-004-2', '51 of 250 missing, 20.4 percent', said(199, 250), 'no total: 21 percent missing');
same('S-KPI-004-2', 'none of 16', said(0, 16), 'no total: 100 percent missing');
same('S-KPI-004-2', 'a group without members', said(0, 0), 'no total: no members');

const values = Array.from({ length: 16 }, (_, place) => (place === 7 ? { secret: true } : { value: place }));
const mayBeShown = values.filter((member) => !member.secret).length;
const note = said(mayBeShown, values.length).replace('total, ', '');
same('S-KPI-004-3', '1 secret', note, '"1 of 16 missing"');

console.log(`${count} cases, ${failed} failed`);
process.exit(failed ? 1 : 0);
