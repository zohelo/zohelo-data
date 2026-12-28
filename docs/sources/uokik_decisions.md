# UOKiK decisions (`uokik_decisions`)

**Built on the manual route (O48, D43); register PLG-020 (decisions) and PLG-021 (concentration decisions) `built`
(#3318, #3319, PR #3330).** The host decyzje.uokik.gov.pl refuses TCP connections from GitHub's runners since 26 Nov
2026 (Dev runs 45814788158 to 45838779384, 45922861093, 45924755912; O44: never gone around), so the owner exports the
index by hand and Landing never contacts the host.

## Own download

1. Open this address in a browser:
   <https://decyzje.uokik.gov.pl/bp/dec_prez.nsf/WWW-wszystkie?ReadViewEntries&OutputFormat=JSON&ExpandView&Start=1&Count=30000>
2. Save the answer unchanged as `uokik_2026.json`, with the year of the download. It begins with `{`; when it begins
   with `<`, the page did not give the data, so try again later.
3. Put the file into the folder `01_landing/uokik_decisions/manual/<YYYY-MM-DD>/` of the private Landing bucket. The
   date is the day of the download; every download gets a new folder.

## Route and contents

Route: the database of decisions of the President of UOKiK, https://decyzje.uokik.gov.pl/bp/dec_prez.nsf, a Lotus
Domino database. The file is its view `WWW-wszystkie`, taken in one request (30 Nov 2026: decision years 2000-2026,
22,597 entries = 12 subject-area categories, 216 year rows, 22,369 decision entries). After the upload `landing: extract` and the dataflow are dispatched by hand; there is no schedule. A few
exports a year, at the owner's choice. The first export (30 Nov 2026) was uploaded to
`01_landing/uokik_decisions/snapshot/data/uokik.json`, outside the drop folder: it is copied once to
`manual/2026-11-30/uokik.json` before the first `landing: extract`, and deleted when the Archive holds the landed copy.

Privacy (O48): the decision cell of the export names the parties and the subject, and a party can be a natural
person. Landing, the Archive (`keep_latest: 1`) and Bronze keep the export as it is, in the private buckets only; Silver
reads only the value right after the labels "Numer decyzji:" and "Data decyzji:", and only in a closed shape, so no
party or subject text reaches Silver, Gold or anything published. Probes and trials print keys, statuses and counts
only.

Landing: the shared `bulk_file` pattern with `manual: "uokik*.json"` (entity `view_www_wszystkie`, format json;
version = the drop folder's date; landed only when the bytes differ from the newest copy).

Bronze `bronze.uokik_decisions_entries` (`ingestion/to_bronze/uokik_decisions/`, shared loader): one row per view
entry, as exported: position (`n` category, `n.m` year, `n.m.k` decision), `@unid`, `@noteid`, `@siblings`,
`@children`, `@descendants`, the entry's one filled cell (Domino pass-thru HTML kept), the view's `@timestamp` and
`@toplevelentries`. A file of another shape (keys, cell kinds, depth, a second filled cell) or whose counts do not add
up (categories vs `@toplevelentries`, decisions per category and per year vs `@descendants`) is rejected into
`bronze.uokik_decisions_rejected_files`; the reason never quotes a cell.

Silver `silver.uokik_decisions` (grain `@unid` x category: a categorised view lists a multi-category decision once per
category, 27 in the export of 30 Nov 2026): the brackets of the pass-thru HTML (`[<b>]Numer decyzji: [</b>]`) are
removed before the tags; number (`AAA-99/9999`, `AAA-AAA-99/9999`, `DOZiK-6/2025`, `DKK2-421-12/19/AI` and the like)
and date (`DD.MM.YYYY`) with `number_status` / `date_status` (`ok`, `none` = no letter or digit, as the one entry with
"-/"; another shape fails the `accepted_values` test and its text is not kept), department signature (the letters
that start the number), year (of the date, else the year row), category as listed (one category has an empty name:
key `unnamed`), link; `is_concentration` = the signature DKK (Departament Kontroli Koncentracji). Tests: grain,
statuses, `uokik_decisions_complete` (decisions per category = its `@descendants`) and
`uokik_decisions_entries_in_silver` (every Bronze decision entry yields a Silver row).

Gold: entity table `gold.uokik_decision` (keyed by `@unid`, its categories joined); build stage
`build_uokik_decisions`, block `decisions` (decisions per year, in total and by category) and block `concentration`
(concentration decisions per year), Poland, frequency A; years without a decision have no row, the year of the newest
export is provisional. kpi false. Licence: `unresolved` (UOKiK's terms would be on uokik.gov.pl, whose robots.txt names
the Claude crawlers, so they are not read): internal only.

Left out: party names and subjects, the decision PDFs and anything in them (fines, legal bases), notifications that
did not end in a published decision, and the pages of uokik.gov.pl. A product group from the subject label is
possible later (owner, 30 Nov) and not built.
