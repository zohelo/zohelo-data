# Sejm API (`sejm`)

**Built (register PLG-024, #481).** Public JSON API of the Sejm without key (https://api.sejm.gov.pl/sejm.html); no
bulk file. robots.txt (`Allow: /`) is read first in every run; one request at a time, 2 s apart, bounded retries
(`ingestion/to_landing/sejm/`, landed by the shared bulk_file pattern). Entities (one answer each, version = download
time, written only when the SHA-256 changed): `terms`; per term 9 and 10 `term<t>_proceedings`, `term<t>_voting_days`,
`term<t>_prints`; one `term<t>_votings_<sitting>` per sitting with votes; `term10_mps`, reduced before Landing to id,
active, club, districtNum, districtName and voivodeship; `term9_members` and `term10_members`, the same fields with
firstName and lastName. Members of parliament hold public office, so their names may be stored
(`ops/access/persons.yaml`); birth data, e-mails, professions and photos never land.
Each
vote has a file of its own with the vote of every member, `term<t>_member_votes_<sitting>_<number>`: at most 800 new
ones per run, the newest sitting first, each read once. The steps of every draft of a law are one file,
`term<t>_process_<number>`, chosen from the lists `term<t>_processes`: at most 400 per run, read again when the list gives
a later change; the published act of a process is `act_<publisher>_<year>_<number>`, read once. The lists of term 9 are read once, those of term 10 every run. A sitting's votings are read every run while it is
one of the two newest sittings of term 10 or while its newest landed copy holds fewer or more votings than the
voting days list gives; then they are held. robots.txt answering 401, 403, 429 or 5xx stops the run (RFC 9309). Restart unit: one answer. Size and history: `ingestion/sources/sejm.yaml`.

Bronze (`ingestion/to_bronze/sejm/`, an unknown item key rejects the file into `bronze.sejm_rejected_files`):
`sejm_terms`, `sejm_proceedings`, `sejm_voting_days`, `sejm_votings`, `sejm_prints`, `sejm_mps`, `sejm_members` (one row per
member and term, with the name), `sejm_member_votes` (one row per vote and member), `sejm_processes` (one row per draft of a law, with its steps),
`sejm_acts` (one row per published act). Silver:
`sejm_sitting_days` (numbered sittings only; planned entries numbered 0 are left out; days after the build date
are not held), `sejm_votings` (totals as published; yes, no and abstain empty for list and traditional votes, and
a traditional vote's other totals sent as 0 empty too), `sejm_prints`, `sejm_mps`, `sejm_member_votes`, `sejm_processes` (final vote, act and entry into force of a law). Gold: entity tables
`parliament_sejm_sitting_days`, `parliament_sejm_votings`, `parliament_sejm_prints`, `parliament_sejm_mps`; build
stage `build_sejm` (blocks `sitting_days`, `votings`, `prints`: counts per month, Poland, only months with an event);
draft KPIs `sejm_sitting_days`, `sejm_votings`, `sejm_prints` (no v2 map row). Weekly, Monday 19:20 UTC (O46). Licence:
`unresolved` (the API page states no terms), internal only.

Left out: per-option results of list votes,
other personal data of members, clubs (their contact data), committees, interpellations and questions, the
processes of resolutions and other papers, the agenda HTML, print attachments and texts, terms 1 to 8; prints by applicant (the API has
no applicant field, only the title).
